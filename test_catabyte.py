# Pruebas de la limpieza contra un HOME falso (nunca toca el disco real).
#   python3 -m unittest -v test_catabyte
import json
import os
import tempfile
import time
import unittest

TMP = os.path.realpath(tempfile.mkdtemp(prefix="catabyte-test-"))  # realpath: /var → /private/var
os.environ["HOME"] = TMP
os.environ["CATABYTE_HOME"] = os.path.join(TMP, ".catabyte")
os.environ["CATABYTE_APP"] = "1"  # notificaciones a la cola, no a la pantalla
import catabyte  # noqa: E402


def mk(rel, files=("a.bin",)):
    p = os.path.join(TMP, rel)
    os.makedirs(p, exist_ok=True)
    for f in files:
        with open(os.path.join(p, f), "wb") as fh:
            fh.write(b"x" * 1000)
    return p


class Limpieza(unittest.TestCase):
    def test_plugins_y_validacion_de_deps(self):
        nm = mk("proj/node_modules")
        plug = mk(".claude-cuenta2/plugins/mkt/node_modules")
        os.symlink(nm, os.path.join(TMP, "proj2_node_modules_link"))
        mk("proj2")
        os.symlink(os.path.join(TMP, "proj"), os.path.join(TMP, "proj2/linked"))
        self.assertTrue(catabyte.is_plugin(plug))
        self.assertFalse(catabyte.is_plugin(nm))
        self.assertTrue(catabyte.dep_ok(nm))
        self.assertFalse(catabyte.dep_ok(plug))                                       # plugin
        self.assertFalse(catabyte.dep_ok(os.path.join(TMP, "proj2/linked/node_modules")))  # enlace en la ruta
        self.assertFalse(catabyte.dep_ok(mk("proj/src")))                             # no es dependencia
        self.assertFalse(catabyte.dep_ok("/tmp/node_modules"))                        # fuera de ~

    def test_acciones(self):
        pip = mk("Library/Caches/pip", ("1", "2"))
        mk("Library/Caches/pip/http")
        a = catabyte.clean_action({"path": "~/Library/Caches/pip", "kind": "cache"})
        self.assertEqual(a["kind"], "empty")
        self.assertEqual(catabyte.run_clean_action(a), (True, ""))
        self.assertTrue(os.path.isdir(pip))
        self.assertEqual(os.listdir(pip), [])
        self.assertEqual(catabyte.clean_action({"path": "~/Library/Logs", "kind": "cache"}),
                         {"why": "revisión manual"})
        self.assertIn("why", catabyte.clean_action({"path": "~/.cache/uv", "kind": "cache"}))  # no existe
        mk("Library/Containers/com.docker.docker")
        catabyte.DOCKER_SOCKS = [os.path.join(TMP, "no.sock")]  # daemon apagado
        self.assertIn("docker", catabyte.clean_action({"path": "~/Library/Containers/com.docker.docker"})["why"].lower())
        catabyte.CLEAN_ACTIONS["falta/tool"] = ("run", [["no-existe-xyz"]], True)
        mk("falta/tool")
        self.assertEqual(catabyte.clean_action({"path": "~/falta/tool"}), {"why": "no encontré no-existe-xyz"})
        catabyte.CLEAN_ACTIONS["corre/tool"] = ("run", [["true"], ["false"]], True)
        mk("corre/tool")
        ok, _ = catabyte.run_clean_action(catabyte.clean_action({"path": "~/corre/tool"}))
        self.assertFalse(ok)  # el segundo comando falla → error

    def test_daemon_solo_ejecuta_ids_validos(self):
        venv = mk("viejo/.venv")
        keep = mk("viejo/src")
        cands = [{"path": "~/viejo/.venv", "kind": "deps", "title": ".venv viejo", "size": 1,
                  "cmd": "rm -rf ~/viejo/.venv", "note": ""},
                 {"path": "~/Library/Logs", "kind": "cache", "title": "Logs", "size": 1,
                  "cmd": "open ~/Library/Logs", "note": ""}]
        catabyte.ensure_dirs()
        catabyte.write_json(catabyte.LATEST_PATH, {"candidates": cands})
        d = catabyte.Daemon(catabyte.load_config())
        d.start_scan = lambda *a: None
        self.assertFalse(d.start_clean(["~/Library/Logs", "~/inventado", "/"])["started"])
        self.assertTrue(d.start_clean(["~/viejo/.venv", "~/inventado"])["started"])
        for _ in range(50):
            if not d.clean.get("running"):
                break
            time.sleep(0.2)
        self.assertEqual([i["state"] for i in d.clean["items"]], ["ok"])
        self.assertFalse(os.path.exists(venv))
        self.assertTrue(os.path.isdir(keep))
        with open(catabyte.CLEAN_LOG, encoding="utf-8") as f:
            self.assertIn(".venv viejo", f.read())
        self.assertTrue(any(p["title"] == "Limpieza terminada" for p in catabyte.PENDING))
        json.dumps(d.clean)  # lo sirve /api/clean


def esperar(d):
    for _ in range(50):
        if not d.clean.get("running"):
            return
        time.sleep(0.2)


class Explorador(unittest.TestCase):
    def test_reglas_de_que_se_puede_borrar(self):
        mk("Library/Mobile Documents/com~apple~CloudDocs/x")
        mk("Library/Caches/Google")
        mk("Pictures/Photos Library.photoslibrary/originals")
        mk("Downloads/iso")
        H = TMP
        self.assertIsNone(catabyte.deletable(H + "/Library/Caches/Google"))
        self.assertIsNone(catabyte.deletable(H + "/Downloads/iso"))
        self.assertIsNone(catabyte.deletable("~/Downloads/iso"))
        self.assertIn("iCloud", catabyte.deletable(H + "/Library/Mobile Documents/com~apple~CloudDocs/x"))
        self.assertIn("fototeca", catabyte.deletable(H + "/Pictures/Photos Library.photoslibrary/originals"))
        self.assertIn("contiene", catabyte.deletable(H + "/Pictures"))           # ancestro de protegido
        self.assertIn("base", catabyte.deletable(H + "/Library/Caches"))          # la carpeta en sí
        mk(".claude-cuenta2/projects/x")
        self.assertIn("base", catabyte.deletable(H + "/.claude-cuenta2"))         # config de Claude Code
        self.assertIsNone(catabyte.deletable(H + "/.claude-cuenta2/projects/x"))
        self.assertIsNotNone(catabyte.deletable(H + "/Library"))
        self.assertIn("fuera", catabyte.deletable(H))
        self.assertIn("fuera", catabyte.deletable("/etc"))
        self.assertIn("fuera", catabyte.deletable(H + "/Downloads/../../etc"))   # .. no escapa
        self.assertIn("no existe", catabyte.deletable(H + "/Downloads/nada"))
        os.symlink(H + "/Downloads", H + "/atajo")
        self.assertIn("enlace", catabyte.deletable(H + "/atajo/iso"))

    def test_papelera_sin_pisar_y_definitivo(self):
        trash = mk(".Trash", ())
        a = mk("proyA/build")
        b = mk("proyB/build")
        mk(".Trash/build")  # ya hay uno con ese nombre
        d = catabyte.Daemon(catabyte.load_config())
        d.start_scan = lambda *x: None
        self.assertFalse(d.start_clean([], [a], mode="cualquiera")["started"])
        r = d.start_clean([], [a, b, TMP + "/.ssh-no", TMP + "/Library"], mode="trash")
        self.assertTrue(r["started"])
        self.assertEqual(len(r["rejected"]), 2)
        esperar(d)
        self.assertFalse(os.path.exists(a) or os.path.exists(b))
        self.assertEqual(sorted(os.listdir(trash)), ["build", "build 2", "build 3"])
        # lo que ya está en la Papelera se borra de verdad, no se vuelve a mover
        d.start_clean([], [trash + "/build 2"], mode="trash")
        esperar(d)
        self.assertEqual(sorted(os.listdir(trash)), ["build", "build 3"])

    def test_padre_e_hijo_se_borra_una_vez(self):
        padre = mk("viejo2/app")
        hijo = mk("viejo2/app/node_modules")
        d = catabyte.Daemon(catabyte.load_config())
        d.start_scan = lambda *x: None
        d.start_clean([], [hijo, padre], mode="delete")
        esperar(d)
        self.assertEqual([i["state"] for i in d.clean["items"]], ["ok"])  # solo el padre
        self.assertFalse(os.path.exists(padre))


if __name__ == "__main__":
    unittest.main()
