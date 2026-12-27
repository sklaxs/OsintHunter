import json
import shutil
import subprocess
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
NODE = shutil.which("node")


@unittest.skipUnless(NODE, "Node.js no está instalado en este entorno")
class I18nDictionaryTests(unittest.TestCase):
    def run_node(self, source: str) -> subprocess.CompletedProcess:
        result = subprocess.run(
            [NODE, "-e", source],
            cwd=ROOT,
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr or result.stdout)
        return result

    def test_french_dictionary_matches_english(self):
        result = self.run_node(r"""
const fs = require('fs');
const vm = require('vm');
const context = vm.createContext({ I18N: { load() {} } });
vm.runInContext(fs.readFileSync('web/i18n-en.js', 'utf8'), context);
vm.runInContext(fs.readFileSync('web/i18n-fr.js', 'utf8'), context);
const en = vm.runInContext('I18N_EN', context);
const fr = vm.runInContext('I18N_FR', context);
const report = {};
for (const section of ['text', 'keys']) {
  const enKeys = Object.keys(en[section] || {});
  const frKeys = Object.keys(fr[section] || {});
  report[section] = {
    en: enKeys.length,
    fr: frKeys.length,
    missing: enKeys.filter((key) => !Object.prototype.hasOwnProperty.call(fr[section], key)),
    extra: frKeys.filter((key) => !Object.prototype.hasOwnProperty.call(en[section], key)),
    placeholders: enKeys.filter((key) => Object.prototype.hasOwnProperty.call(fr[section], key) &&
      (en[section][key].match(/\{\}/g) || []).length !== (fr[section][key].match(/\{\}/g) || []).length),
    empty: frKeys.filter((key) => typeof fr[section][key] !== 'string' || !fr[section][key].trim()),
  };
}
console.log(JSON.stringify(report));
""")
        report = json.loads(result.stdout)
        for section in ("text", "keys"):
            with self.subTest(section=section):
                self.assertGreater(report[section]["fr"], 0)
                self.assertEqual(report[section]["fr"], report[section]["en"])
                self.assertEqual(report[section]["missing"], [])
                self.assertEqual(report[section]["extra"], [])
                self.assertEqual(report[section]["placeholders"], [])
                self.assertEqual(report[section]["empty"], [])

    def test_language_selection_and_translation(self):
        result = self.run_node(r"""
const fs = require('fs');
const vm = require('vm');
const core = fs.readFileSync('web/i18n.js', 'utf8');
const en = fs.readFileSync('web/i18n-en.js', 'utf8');
const fr = fs.readFileSync('web/i18n-fr.js', 'utf8');
const output = {};
for (const stored of [null, 'es', 'en', 'fr', 'de']) {
  const context = vm.createContext({ localStorage: { getItem: () => stored } });
  vm.runInContext(core, context);
  vm.runInContext(en, context);
  vm.runInContext(fr, context);
  output[String(stored)] = vm.runInContext(`({
    lang: I18N.lang,
    locale: I18N.locale,
    languages: I18N.languages,
    investigate: I18N.tr('Investigar'),
    deleted: I18N.tr('¿Eliminar 3 nodos del caso?'),
    confidence: I18N.trKey('Nivel de confianza')
  })`, context);
}
console.log(JSON.stringify(output));
""")
        output = json.loads(result.stdout)
        for stored in ("null", "es", "de"):
            with self.subTest(stored=stored):
                self.assertEqual(output[stored]["lang"], "es")
                self.assertEqual(output[stored]["locale"], "es-CL")
                self.assertEqual(output[stored]["investigate"], "Investigar")
                self.assertEqual(output[stored]["deleted"], "¿Eliminar 3 nodos del caso?")
                self.assertEqual(output[stored]["confidence"], "Nivel de confianza")
        self.assertEqual(output["en"]["lang"], "en")
        self.assertEqual(output["en"]["locale"], "en-US")
        self.assertEqual(output["en"]["investigate"], "Investigate")
        self.assertEqual(output["en"]["deleted"], "Delete 3 nodes from the case?")
        self.assertEqual(output["en"]["confidence"], "Confidence level")
        self.assertEqual(output["fr"]["lang"], "fr")
        self.assertEqual(output["fr"]["locale"], "fr-FR")
        self.assertEqual(output["fr"]["investigate"], "Investigator")
        self.assertEqual(output["fr"]["deleted"], "Supprimer 3 nœuds de l’affaire ?")
        self.assertEqual(output["fr"]["confidence"], "Niveau de confiance")
        self.assertEqual(output["fr"]["languages"], ["es", "en", "fr"])


class I18nBootstrapTests(unittest.TestCase):
    def test_bootstrap_loads_after_dictionaries(self):
        html = (ROOT / "web" / "index.html").read_text(encoding="utf-8")
        assets = ["i18n.js", "i18n-en.js", "i18n-fr.js", "i18n-init.js", "panels.js", "app.js"]
        positions = [html.index(f'"{asset}"') for asset in assets]
        self.assertEqual(positions, sorted(positions))

    def test_ai_prompt_uses_selected_language(self):
        from app import analysis

        for lang, expected in (("es", "español"), ("en", "inglés"), ("fr", "francés"), ("de", "español")):
            with self.subTest(lang=lang), mock.patch.dict(analysis.settings.data, {"lang": lang}):
                prompt = analysis._ai_system()
                self.assertNotIn("{idioma}", prompt)
                self.assertIn(f"perfil breve de la persona en {expected} con lo que se puede afirmar con seguridad", prompt)
                self.assertIn(f"frase corta en {expected}", prompt)
                self.assertIn("Los valores de «veredicto» van siempre tal cual, en español.", prompt)


if __name__ == "__main__":
    unittest.main()
