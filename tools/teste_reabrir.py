import os, subprocess, sys, tkinter
SAIDA = os.environ.get("SAIDA_TESTE") or os.path.join(os.path.dirname(sys.executable), "saida")
if "--filho" in sys.argv:
    r = tkinter.Tk(); r.destroy()
    open(os.path.join(SAIDA, sys.argv[2] + ".txt"), "w").write("ok")
    sys.exit()
limpo = sys.argv[1] == "limpo"
env = dict(os.environ)
if limpo:
    env = {k: v for k, v in env.items() if not (k.startswith("_PYI_") or k.startswith("_MEI"))}
    env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
subprocess.Popen([sys.executable, "--filho", sys.argv[1]], close_fds=True, env=env,
                 creationflags=0x00000008 | 0x00000200)
