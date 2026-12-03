import json
import unittest
from pathlib import Path


class HandoffMessages(unittest.TestCase):
    def test_codex_writer_confirmation(self):
        expected = {
            "en": ("each new request", "if authorized", "new subagent", "inherits this context", "exact path only",
                   "await confirmation", "only report success", "report the failure", "no fallback", "no bypass of denied access", "do not suggest /new"),
            "pt-BR": ("cada novo pedido", "se autorizado", "novo subagente", "herde este contexto", "somente no caminho exato",
                      "aguarde a confirmação", "só declare sucesso", "informe a falha", "sem fallback", "sem contornar acesso negado", "não sugira /new"),
            "es": ("cada nueva petición", "si está autorizada", "nuevo subagente", "herede este contexto", "solo en la ruta exacta",
                   "espera la confirmación", "solo declara éxito", "informa del fallo", "sin alternativa", "sin eludir una denegación de acceso", "no sugieras /new"),
        }
        catalogues = Path(__file__).resolve().parent.parent / "plugins" / "sync_relay" / "messages"
        for lang, phrases in expected.items():
            messages = json.loads((catalogues / f"{lang}.json").read_text("utf-8"))
            instruction = messages["handoff_how_codex"]
            for phrase in (*phrases, "spawn_agent"):
                with self.subTest(lang=lang, phrase=phrase):
                    self.assertIn(phrase, instruction)
            with self.subTest(lang=lang):
                self.assertNotIn("fork_context", instruction)
                self.assertLess(len(messages["handoff_request"]), 1800)
                summary = messages["handoff_summary_request"].format(start="<!-- sync-relay-summary -->", end="<!-- /sync-relay-summary -->", max=1200)
                request = messages["handoff_request"].format(file="/example/handoff.md", max=8000, how=instruction, summary=summary)
                self.assertLessEqual(len((request + "\n\n" + messages["reminder"]).encode("utf-16-le")) // 2, 9000)


class EsperaDeSubagente(unittest.TestCase):
    """Claude: the band waits for live agents; telling the model to wait made it end the turn without writing ('passagem nao gravada')."""
    FRASES = {"en": "do not write yet", "pt-BR": "não grave ainda", "es": "no escribas todavía"}

    def test_pedido_do_claude_nao_manda_esperar_e_o_do_codex_manda(self):
        catalogues = Path(__file__).resolve().parent.parent / "plugins" / "sync_relay" / "messages"
        for lang, frase in self.FRASES.items():
            m = json.loads((catalogues / f"{lang}.json").read_text("utf-8"))
            with self.subTest(lang=lang):
                self.assertNotIn(frase, m["handoff_request"])
                self.assertNotIn(frase, m["handoff_how_claude"])
                self.assertIn(frase, m["handoff_how_codex"])


class FraseDeRecriarTarefas(unittest.TestCase):
    def test_handoff_tasks_nas_tres_linguas(self):
        catalogues = Path(__file__).resolve().parent.parent / "plugins" / "sync_relay" / "messages"
        for lang in ("en", "pt-BR", "es"):
            m = json.loads((catalogues / f"{lang}.json").read_text("utf-8"))
            with self.subTest(lang=lang):
                self.assertIn("{tool}", m["handoff_tasks"])
                self.assertLess(len(m["handoff_tasks"]), 260)


class AvisoDeJobsDoCodex(unittest.TestCase):
    """O /clear dispara o SessionEnd do plugin Codex do Claude Code, que deixa job vivo orfao no Windows."""

    def test_passagem_e_aviso_de_parada_citam_codex_status(self):
        catalogues = Path(__file__).resolve().parent.parent / "plugins" / "sync_relay" / "messages"
        for lang in ("en", "pt-BR", "es"):
            m = json.loads((catalogues / f"{lang}.json").read_text("utf-8"))
            for chave in ("handoff_request", "stop_warning"):
                with self.subTest(lang=lang, chave=chave):
                    self.assertIn("/codex:status", m[chave])
            with self.subTest(lang=lang, chave="handoff_request-acoes"):
                for cmd in ("/codex:result", "/codex:cancel"):
                    self.assertIn(cmd, m["handoff_request"])
