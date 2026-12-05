"""
Overlay de Campanha - Path of Exile 2
--------------------------------------
Lê o Client.txt do jogo, descobre em qual zona você está e mostra por cima do
jogo tudo o que é garantido ali (pontos de Weapon Set, buffs, gemas, itens...).

- Roda em segundo plano, com ícone na bandeja do Windows (perto do relógio).
- Atualiza os dados (objetivos.json) direto do repositório no GitHub.
- Atualiza o próprio .exe quando sai uma versão nova (GitHub Releases).

Dados do usuário ficam em %APPDATA%\\OverlayCampanhaPoE2:
  config.json, progresso.json, notas.json, zonas_novas.json,
  objetivos.json (cópia baixada do repositório), obs_objetivos.txt
"""
import json
import os
import queue
import re
import shutil
import subprocess
import sys
import threading
import time
import unicodedata
import urllib.request
from datetime import datetime

VERSAO = "dev"                      # o GitHub Actions troca pela tag (ex.: v1.2.0)
REPO = "guilhermchd/campaigncheck"   # dono/repositório no GitHub
NOME_APP = "OverlayCampanhaPoE2"
NOME_EXE = NOME_APP + ".exe"

IS_WIN = sys.platform == "win32"
CONGELADO = getattr(sys, "frozen", False)
if IS_WIN:
    import ctypes
    from ctypes import wintypes
    user32 = ctypes.windll.user32
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateMutexW.restype = wintypes.HANDLE

try:
    import keyboard  # atalhos globais
except Exception:
    keyboard = None

# pasta do programa (.exe ou .py) e pasta de recursos empacotados
BASE = os.path.dirname(sys.executable if CONGELADO else os.path.abspath(__file__))
RECURSOS = getattr(sys, "_MEIPASS", BASE)
DADOS_DIR = os.path.join(os.environ.get("APPDATA") or BASE, NOME_APP)
os.makedirs(DADOS_DIR, exist_ok=True)


def D(nome):
    return os.path.join(DADOS_DIR, nome)


DEFAULT_CONFIG = {
    "client_txt": "",
    "titulo_janela_jogo": "Path of Exile 2",
    "sempre_visivel": False,
    "opacidade": 0.88,
    "fonte": "Segoe UI",
    "tamanho_fonte": 11,
    "largura": 380,
    "posicao": [40, 140],
    "atalhos": {
        "mostrar_ocultar": "f2",
        "modo_mover": "f3",
        "nota": "f4",
        "resumo_ato": "f5",
        "marcar_proximo": "f6",
    },
    "padroes_entrada": [r"\] : You have entered (.+?)\.?\s*$"],
    "atualizar_dados": True,
    "atualizar_programa": True,
    "minutos_entre_atualizacoes": 10,
}

TIPOS = {
    "pontos": ("★", "#ffd166"),
    "buff": ("✚", "#06d6a0"),
    "res": ("◆", "#4cc9f0"),
    "gema": ("◈", "#c77dff"),
    "suporte": ("◇", "#a0c4ff"),
    "item": ("●", "#f4a261"),
    "desbloqueio": ("⚒", "#e9ecef"),
    "escolha": ("⇄", "#ff70a6"),
    "dica": ("ℹ", "#adb5bd"),
    "nota": ("✎", "#ffffff"),
}
COR_FUNDO = "#101317"
COR_FEITO = "#5c636a"
COR_TITULO = "#ffffff"
COR_SUB = "#8d99ae"


# ----------------------------------------------------------------- utilidades
def norm(s):
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode()
    s = s.casefold().strip()
    s = re.sub(r"^the\s+", "", s)
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def carregar_json(nome, padrao):
    """Retorna (dados, erro)."""
    try:
        with open(D(nome), encoding="utf-8") as f:
            return json.load(f), None
    except FileNotFoundError:
        return padrao, None
    except (json.JSONDecodeError, OSError) as e:
        return padrao, f"{nome}: {e}"


def salvar_json(nome, dados):
    tmp = D(nome + ".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(dados, f, ensure_ascii=False, indent=1)
    os.replace(tmp, D(nome))


def baixar(url, timeout=15):
    req = urllib.request.Request(url, headers={"User-Agent": NOME_APP, "Cache-Control": "no-cache"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def versao_tupla(v):
    return tuple(int(x) for x in re.findall(r"\d+", v or "")[:3]) or (0,)


def preparar_pasta_dados():
    """Migra arquivos da versão antiga (ao lado do programa) e garante objetivos.json."""
    if os.path.normcase(BASE) != os.path.normcase(DADOS_DIR):
        for nome in ("config.json", "progresso.json", "notas.json", "zonas_novas.json"):
            antigo = os.path.join(BASE, nome)
            if os.path.isfile(antigo) and not os.path.exists(D(nome)):
                shutil.copy2(antigo, D(nome))
    if not os.path.exists(D("objetivos.json")):
        embutido = os.path.join(RECURSOS, "objetivos.json")
        if os.path.isfile(embutido):
            shutil.copy2(embutido, D("objetivos.json"))


def candidatos_client_txt():
    raizes = set()
    if IS_WIN:
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as k:
                raizes.add(os.path.normpath(winreg.QueryValueEx(k, "SteamPath")[0]))
        except OSError:
            pass
    for var in ("ProgramFiles(x86)", "ProgramFiles"):
        if os.environ.get(var):
            raizes.add(os.path.join(os.environ[var], "Steam"))
    bibliotecas = set(raizes)
    for r in raizes:
        vdf = os.path.join(r, "steamapps", "libraryfolders.vdf")
        try:
            with open(vdf, encoding="utf-8", errors="ignore") as f:
                for m in re.finditer(r'"path"\s+"([^"]+)"', f.read()):
                    bibliotecas.add(m.group(1).replace("\\\\", "\\"))
        except OSError:
            pass
    saida = [os.path.join(b, "steamapps", "common", "Path of Exile 2", "logs", "Client.txt")
             for b in bibliotecas]
    for var in ("ProgramFiles(x86)", "ProgramFiles"):
        if os.environ.get(var):
            saida.append(os.path.join(os.environ[var], "Grinding Gear Games",
                                      "Path of Exile 2", "logs", "Client.txt"))
    return saida


# -------------------------------------------------------- Windows: utilidades
_MUTEX = []


def ja_esta_rodando(esperar=0.0):
    """Evita abrir duas cópias. Após uma atualização, espera a cópia antiga fechar."""
    if not IS_WIN:
        return False
    fim = time.time() + esperar
    while True:
        h = kernel32.CreateMutexW(None, False, "Local\\" + NOME_APP + "_mutex")
        if ctypes.get_last_error() != 183:  # ERROR_ALREADY_EXISTS
            _MUTEX.append(h)
            return False
        kernel32.CloseHandle(h)
        if time.time() >= fim:
            return True
        time.sleep(0.5)


CHAVE_RUN = r"Software\Microsoft\Windows\CurrentVersion\Run"


def iniciar_com_windows(ativar=None):
    """Sem argumento: retorna se está ativo. Com argumento: ativa/desativa."""
    if not (IS_WIN and CONGELADO):
        return False
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, CHAVE_RUN, 0, winreg.KEY_ALL_ACCESS) as k:
        if ativar is None:
            try:
                winreg.QueryValueEx(k, NOME_APP)
                return True
            except OSError:
                return False
        if ativar:
            winreg.SetValueEx(k, NOME_APP, 0, winreg.REG_SZ, f'"{sys.executable}"')
        else:
            try:
                winreg.DeleteValue(k, NOME_APP)
            except OSError:
                pass
        return ativar


def limpar_versao_antiga():
    if CONGELADO:
        velho = sys.executable + ".old"
        for _ in range(10):
            try:
                if os.path.exists(velho):
                    os.remove(velho)
                return
            except OSError:
                time.sleep(0.5)


# ------------------------------------------------------------- atualizações
def atualizar_dados(fila, silencioso=True):
    url = f"https://raw.githubusercontent.com/{REPO}/main/objetivos.json"
    try:
        novo = baixar(url)
        json.loads(novo.decode("utf-8"))          # só aceita JSON válido
        try:
            with open(D("objetivos.json"), "rb") as f:
                atual = f.read()
        except OSError:
            atual = b""
        if novo != atual:
            with open(D("objetivos.json.tmp"), "wb") as f:
                f.write(novo)
            os.replace(D("objetivos.json.tmp"), D("objetivos.json"))
            fila.put(("dados_novos",))
            fila.put(("aviso", "✔ Dados da campanha atualizados"))
        elif not silencioso:
            fila.put(("aviso", "Dados já estão atualizados"))
    except Exception as e:
        if not silencioso:
            fila.put(("aviso", f"Não consegui atualizar os dados: {e}"))


def atualizar_programa(fila, silencioso=True):
    """Baixa a release mais nova e reinicia. Só funciona no .exe."""
    if not CONGELADO:
        if not silencioso:
            fila.put(("aviso", "Atualização do programa só funciona no .exe"))
        return
    try:
        info = json.loads(baixar(f"https://api.github.com/repos/{REPO}/releases/latest"))
        tag = info.get("tag_name", "")
        if versao_tupla(tag) <= versao_tupla(VERSAO):
            if not silencioso:
                fila.put(("aviso", f"Você já está na versão mais nova ({VERSAO})"))
            return
        asset = next((a for a in info.get("assets", []) if a["name"].lower() == NOME_EXE.lower()), None)
        if not asset:
            return
        fila.put(("aviso", f"Baixando versão {tag}…"))
        exe = sys.executable
        dados = baixar(asset["browser_download_url"], timeout=120)
        if len(dados) < 1_000_000:  # proteção contra download quebrado
            raise RuntimeError("download incompleto")
        with open(exe + ".new", "wb") as f:
            f.write(dados)
        if os.path.exists(exe + ".old"):
            os.remove(exe + ".old")
        os.replace(exe, exe + ".old")      # Windows permite renomear o .exe em uso
        os.replace(exe + ".new", exe)
        fila.put(("reiniciar", exe))
    except Exception as e:
        if not silencioso:
            fila.put(("aviso", f"Não consegui atualizar o programa: {e}"))


def thread_atualizacoes(cfg, fila, parar):
    if cfg.get("atualizar_programa", True):
        atualizar_programa(fila)
    while not parar.is_set():
        if cfg.get("atualizar_dados", True):
            atualizar_dados(fila)
        parar.wait(max(1, cfg.get("minutos_entre_atualizacoes", 10)) * 60)


# --------------------------------------------------------------- leitura do log
class LogParser:
    RE_GERA = re.compile(r'Generating level (\d+) area "([^"]+)"')
    RE_NIVEL = re.compile(r"\] : (.+?) \(([^)]+)\) is now level (\d+)")
    RE_CENA = re.compile(r"\[SCENE\] Set Source \[(.+?)\]\s*$")
    RE_IGNORAR = re.compile(r"^\(.*\)$|^Act \d+$|^Interlude|^Atlas$", re.I)
    # "You have received 2 Weapon Set Passive Skill Points." / "Fulano has received +30 to [Spirit|Spirit]."
    RE_RECOMPENSA = re.compile(r"\] : (?:You have received|\S+ has received) (.+?)\.?\s*$")
    RE_COLCHETE = re.compile(r"\[(?:[^|\]]*\|)?([^\]]+)\]")

    def __init__(self, padroes):
        self.re_entrada = [re.compile(p) for p in padroes]

    def feed(self, linha):
        m = self.RE_GERA.search(linha)
        if m:
            return [("area", m.group(2), int(m.group(1)))]
        m = self.RE_CENA.search(linha)
        if m:
            nome = m.group(1).strip()
            return [] if self.RE_IGNORAR.match(nome) else [("zona", nome)]
        m = self.RE_NIVEL.search(linha)
        if m:
            return [("nivel", m.group(1), int(m.group(3)))]
        m = self.RE_RECOMPENSA.search(linha)
        if m:
            return [("recompensa", self.RE_COLCHETE.sub(r"\1", m.group(1)))]
        for r in self.re_entrada:
            m = r.search(linha)
            if m:
                return [("zona", m.group(1).strip())]
        return []


def thread_log(caminho, fila, parser, parar):
    pos = 0
    try:
        tam = os.path.getsize(caminho)
        with open(caminho, "rb") as f:
            f.seek(max(0, tam - 2_000_000))
            texto = f.read().decode("utf-8", "ignore")
        ultimo = {}
        sessao = None
        re_pid = re.compile(r"\[\w+ Client (\d+)\]")
        for linha in texto.splitlines():
            m = re_pid.search(linha)
            if m and m.group(1) != sessao:
                sessao = m.group(1)            # jogo reaberto: nível antigo não vale
                ultimo.pop("nivel", None)
            for ev in parser.feed(linha):
                ultimo[ev[0]] = ev
        for k in ("nivel", "area", "zona"):   # recompensas antigas não são reprocessadas
            if k in ultimo:
                fila.put(ultimo[k])
        pos = tam
    except OSError as e:
        fila.put(("erro", f"Não consegui ler o Client.txt: {e}"))

    while not parar.is_set():
        try:
            tam = os.path.getsize(caminho)
            if tam < pos:
                pos = 0
            if tam > pos:
                with open(caminho, "rb") as f:
                    f.seek(pos)
                    dados = f.read()
                fim = dados.rfind(b"\n")
                if fim != -1:
                    pos += fim + 1
                    for linha in dados[:fim + 1].decode("utf-8", "ignore").splitlines():
                        for ev in parser.feed(linha):
                            fila.put(ev)
        except OSError:
            pass
        time.sleep(0.25)


# ------------------------------------------------------------------- dados
class Dados:
    def __init__(self):
        self.recarregar()

    def recarregar(self):
        self.obj, self.erro = carregar_json("objetivos.json", {"zonas": []})
        self.notas, _ = carregar_json("notas.json", {})
        self.progresso, _ = carregar_json("progresso.json", {"feitos": []})
        self.novas, _ = carregar_json("zonas_novas.json", {})
        self.indice = {}
        for z in self.obj.get("zonas", []):
            for nome in [z.get("zona", "")] + z.get("aliases", []):
                self.indice[norm(nome)] = z

    def zona(self, nome):
        return self.indice.get(norm(nome))

    def _chave_zona(self, nome):
        z = self.zona(nome)
        return (norm(z["zona"]) if z else norm(nome)), z

    def itens(self, nome):
        saida = []
        chave_z, z = self._chave_zona(nome)
        if z:
            for it in z.get("itens", []):
                saida.append(dict(it, chave=f"{chave_z}|{it['texto']}"))
        for txt in self.notas.get(chave_z, {}).get("notas", []):
            saida.append({"tipo": "nota", "texto": txt, "como": "",
                          "chave": f"{chave_z}|nota|{txt}"})
        return saida

    def feito(self, chave):
        return chave in self.progresso["feitos"]

    def alternar(self, chave):
        f = self.progresso["feitos"]
        f.remove(chave) if chave in f else f.append(chave)
        if chave in self.progresso.get("auto", []):
            self.progresso["auto"].remove(chave)
        salvar_json("progresso.json", self.progresso)

    def feito_auto(self, chave):
        return chave in self.progresso.get("auto", [])

    def auto_marcar(self, texto, zona_atual, ato_atual, visitas):
        """Marca o item pendente cuja regra 'detectar' bate com a recompensa recebida.
        Preferência: zona atual > mesmo ato > zona visitada mais recentemente > ordem da campanha."""
        z_atual = self.zona(zona_atual) if zona_atual else None
        candidatos = []
        for ordem, z in enumerate(self.obj.get("zonas", [])):
            for it in z.get("itens", []):
                rx = it.get("detectar")
                if not rx:
                    continue
                try:
                    if not re.search(rx, texto, re.I):
                        continue
                except re.error:
                    continue
                chave = f"{norm(z['zona'])}|{it['texto']}"
                if self.feito(chave):
                    continue
                nota = (z is z_atual, z.get("ato") == ato_atual,
                        visitas.get(norm(z["zona"]), -1), -ordem)
                candidatos.append((nota, z, it, chave))
        if not candidatos:
            return None
        _, z, it, chave = max(candidatos, key=lambda c: c[0])
        self.progresso["feitos"].append(chave)
        self.progresso.setdefault("auto", []).append(chave)
        salvar_json("progresso.json", self.progresso)
        return z, it

    def contagem_ato(self, ato):
        total = feitos = 0
        for z in self.zonas_do_ato(ato):
            for it in self.itens(z["zona"]):
                if it["tipo"] in ("dica", "nota"):
                    continue
                total += 1
                feitos += self.feito(it["chave"])
        return feitos, total

    def zerar_progresso(self):
        self.progresso = {"feitos": []}
        salvar_json("progresso.json", self.progresso)

    def add_nota(self, nome, texto):
        chave_z, z = self._chave_zona(nome)
        e = self.notas.setdefault(chave_z, {"zona": z["zona"] if z else nome, "notas": []})
        e["notas"].append(texto)
        salvar_json("notas.json", self.notas)

    def remover_nota(self, nome, texto):
        chave_z, _ = self._chave_zona(nome)
        e = self.notas.get(chave_z)
        if e and texto in e["notas"]:
            e["notas"].remove(texto)
            salvar_json("notas.json", self.notas)

    def registrar_nova(self, nome, area_id, nivel):
        if self.zona(nome) or nome in self.novas:
            return
        self.novas[nome] = {"id_area": area_id, "nivel_area": nivel,
                            "visto_em": datetime.now().isoformat(timespec="seconds")}
        salvar_json("zonas_novas.json", self.novas)

    def zonas_do_ato(self, ato):
        return [z for z in self.obj.get("zonas", []) if z.get("ato") == ato]


# ------------------------------------------------------------ ícone da bandeja
def criar_bandeja(fila):
    try:
        import pystray
        from PIL import Image
    except Exception:
        return None
    try:
        img = Image.open(os.path.join(RECURSOS, "icone.ico"))
    except Exception:
        img = Image.new("RGB", (64, 64), "#ffd166")

    def acao(nome):
        return lambda *_: fila.put(("atalho", nome))

    menu = pystray.Menu(
        pystray.MenuItem(f"Overlay Campanha PoE2 ({VERSAO})", None, enabled=False),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("Mostrar / ocultar (F2)", acao("mostrar_ocultar"), default=True),
        pystray.MenuItem("Modo mover (F3)", acao("modo_mover")),
        pystray.MenuItem("Resumo do ato (F5)", acao("resumo_ato")),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("Atualizar dados agora", acao("atualizar_dados")),
        pystray.MenuItem("Verificar nova versão", acao("atualizar_programa")),
        pystray.MenuItem("Abrir pasta de dados", acao("abrir_pasta")),
        pystray.MenuItem("Zerar progresso (nova campanha)", acao("zerar")),
        pystray.MenuItem("Iniciar com o Windows", acao("autostart"),
                         checked=lambda _i: iniciar_com_windows(), visible=CONGELADO),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("Sair", acao("sair")),
    )
    icone = pystray.Icon(NOME_APP, img, "Overlay Campanha PoE2", menu)
    threading.Thread(target=icone.run, daemon=True).start()
    return icone


# ------------------------------------------------------------------ janela
def rodar():
    if ja_esta_rodando(esperar=15 if "--apos-atualizacao" in sys.argv else 0):
        return
    limpar_versao_antiga()
    preparar_pasta_dados()

    import tkinter as tk
    from tkinter import filedialog, messagebox, simpledialog

    cfg, _ = carregar_json("config.json", {})
    cfg = {**DEFAULT_CONFIG, **cfg,
           "atalhos": {**DEFAULT_CONFIG["atalhos"], **cfg.get("atalhos", {})}}

    root = tk.Tk()
    root.title("Overlay Campanha PoE2")
    root.withdraw()

    caminho = cfg.get("client_txt")
    if not caminho or not os.path.isfile(caminho):
        caminho = next((c for c in candidatos_client_txt() if os.path.isfile(c)), "")
    if not caminho:
        messagebox.showinfo("Overlay PoE2", "Não achei o Client.txt automaticamente.\n"
                            "Selecione: pasta do jogo > logs > Client.txt")
        caminho = filedialog.askopenfilename(title="Selecione o Client.txt",
                                             filetypes=[("Client.txt", "Client.txt"), ("Todos", "*.*")])
        if not caminho:
            return
    cfg["client_txt"] = caminho
    salvar_json("config.json", cfg)

    dados = Dados()
    fila = queue.Queue()
    parar = threading.Event()
    threading.Thread(target=thread_log, daemon=True,
                     args=(caminho, fila, LogParser(cfg["padroes_entrada"]), parar)).start()
    threading.Thread(target=thread_atualizacoes, daemon=True, args=(cfg, fila, parar)).start()
    bandeja = criar_bandeja(fila)

    est = {"zona": None, "area_id": None, "nivel_area": None, "char": None, "nivel_char": None,
           "mover": False, "visivel": True, "resumo": False, "alpha": None, "erro": None,
           "aviso": None, "aviso_ate": 0, "ato": None, "visitas": {}, "n_visita": 0,
           "ult_recompensa": ("", 0.0)}

    root.overrideredirect(True)
    root.attributes("-topmost", True)
    root.configure(bg=COR_FUNDO)
    root.geometry(f"+{cfg['posicao'][0]}+{cfg['posicao'][1]}")
    caixa = tk.Frame(root, bg=COR_FUNDO, padx=12, pady=10,
                     highlightthickness=1, highlightbackground="#2b3036")
    caixa.pack(fill="both", expand=True)
    root.deiconify()

    F, T, W = cfg["fonte"], cfg["tamanho_fonte"], cfg["largura"]

    # ---- estilo da janela no Windows
    def hwnd():
        return user32.GetParent(root.winfo_id())

    GWL_EXSTYLE, LAYERED, TRANSP, TOOLWIN, APPWIN = -20, 0x80000, 0x20, 0x80, 0x40000

    def aplicar_estilo(atravessa):
        if not IS_WIN:
            return
        h = hwnd()
        estilo = (user32.GetWindowLongW(h, GWL_EXSTYLE) | LAYERED | TOOLWIN) & ~APPWIN
        estilo = estilo | TRANSP if atravessa else estilo & ~TRANSP
        user32.SetWindowLongW(h, GWL_EXSTYLE, estilo)

    def manter_no_topo():
        if IS_WIN:
            user32.SetWindowPos(hwnd(), -1, 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010)

    def foco_no_jogo_ou_aqui():
        if not IS_WIN:
            return True
        h = user32.GetForegroundWindow()
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(h, ctypes.byref(pid))
        if pid.value == os.getpid():
            return True
        n = user32.GetWindowTextLengthW(h)
        buf = ctypes.create_unicode_buffer(n + 1)
        user32.GetWindowTextW(h, buf, n + 1)
        return buf.value.strip() == cfg["titulo_janela_jogo"]

    # ---- arrastar
    arrasto = {}

    def ini_arrasto(e):
        arrasto["x"], arrasto["y"] = e.x_root - root.winfo_x(), e.y_root - root.winfo_y()

    def mover(e):
        if est["mover"] and arrasto:
            root.geometry(f"+{e.x_root - arrasto['x']}+{e.y_root - arrasto['y']}")

    def fim_arrasto(_e):
        cfg["posicao"] = [root.winfo_x(), root.winfo_y()]
        salvar_json("config.json", cfg)

    # ---- desenho
    def lbl(texto, cor=COR_TITULO, tam=T, peso="normal"):
        w = tk.Label(caixa, text=texto, fg=cor, bg=COR_FUNDO, font=(F, tam, peso),
                     justify="left", anchor="w", wraplength=W)
        w.pack(fill="x", anchor="w")
        for b, fn in (("<ButtonPress-1>", ini_arrasto), ("<B1-Motion>", mover),
                      ("<ButtonRelease-1>", fim_arrasto), ("<Button-3>", menu_contexto)):
            w.bind(b, fn, add="+")
        return w

    def linha_item(it):
        icone, cor = TIPOS.get(it.get("tipo"), ("•", COR_TITULO))
        feito = dados.feito(it["chave"])
        texto = f"{'✔' if feito else icone}  {it['texto']}" + ("  (?)" if it.get("conferir") else "")
        if feito and dados.feito_auto(it["chave"]):
            texto += "  · auto"
        w = lbl(texto, COR_FEITO if feito else cor, T, "normal" if feito else "bold")
        if it.get("como"):
            lbl(f"     {it['como']}", COR_FEITO if feito else COR_SUB, T - 2)

        def clique(_e, ch=it["chave"]):
            if est["mover"]:
                dados.alternar(ch)
                desenhar()
        w.bind("<Double-Button-1>", clique, add="+")
        if it["tipo"] == "nota":
            w.bind("<Button-3>", lambda _e, t=it["texto"]: apagar_nota(t), add="+")
        return texto

    def desenhar():
        for w in caixa.winfo_children():
            w.destroy()
        obs = []
        if dados.erro:
            lbl("⚠ Erro no objetivos.json:", "#ff6b6b", T, "bold")
            lbl(dados.erro, "#ff6b6b", T - 2)
        if est["erro"]:
            lbl(est["erro"], "#ff6b6b", T - 1)
        if est["aviso"] and time.time() < est["aviso_ate"]:
            lbl(est["aviso"], "#06d6a0", T - 1)

        zona = est["zona"]
        z = dados.zona(zona) if zona else None
        nivel = f"Área nv {est['nivel_area']}" if est["nivel_area"] else ""
        if est["nivel_char"]:
            nivel += f"   ·   Você nv {est['nivel_char']}"

        if est["resumo"]:
            ato = z["ato"] if z else None
            lbl(f"Pendências — {ato or '?'}", COR_TITULO, T + 2, "bold")
            obs.append(f"Pendências — {ato or '?'}")
            algum = False
            for zz in dados.zonas_do_ato(ato) if ato else []:
                pend = [i for i in dados.itens(zz["zona"])
                        if not dados.feito(i["chave"]) and i["tipo"] != "dica"]
                if pend:
                    algum = True
                    lbl(zz["zona"], COR_SUB, T, "bold")
                    obs.append(zz["zona"])
                    for i in pend:
                        ic, cor = TIPOS.get(i["tipo"], ("•", COR_TITULO))
                        lbl(f"  {ic} {i['texto']}", cor, T - 1)
                        obs.append(f"  {ic} {i['texto']}")
            if not algum:
                lbl("Tudo feito neste ato! ✔", "#06d6a0", T)
        elif not zona:
            lbl("Aguardando você entrar numa zona…", COR_SUB, T)
        else:
            titulo = f"{z['ato']} · {z['zona']}" if z else zona
            lbl(titulo, COR_TITULO, T + 2, "bold")
            obs.append(titulo)
            if z:
                f_, t_ = dados.contagem_ato(z["ato"])
                nivel += ("   ·   " if nivel else "") + f"{z['ato']}: {f_}/{t_} feitos"
            if nivel:
                lbl(nivel, COR_SUB, T - 2)
            itens = dados.itens(zona)
            if not z:
                lbl("Zona sem dados (nova?) — F4 para anotar o que tem aqui", "#ffd166", T - 1)
            if not itens and z:
                lbl("Nada garantido aqui. Pode seguir em frente.", COR_SUB, T)
                obs.append("Nada garantido aqui.")
            for it in itens:
                t = linha_item(it)
                obs.append(t + (f" — {it['como']}" if it.get("como") else ""))

        if est["mover"]:
            a = cfg["atalhos"]
            lbl(f"MODO MOVER — arraste · duplo-clique marca feito · botão direito = menu\n"
                f"{a['mostrar_ocultar'].upper()} ocultar · {a['modo_mover'].upper()} travar · "
                f"{a['nota'].upper()} nota · {a['resumo_ato'].upper()} resumo · "
                f"{a['marcar_proximo'].upper()} marcar próximo", "#ffd166", T - 3)
            if keyboard is None:
                lbl("Atalhos de teclado indisponíveis", "#ff6b6b", T - 3)
            lbl("★ pontos  ✚ buff  ◆ resist.  ◈ gema  ◇ suporte  ● item  ⇄ escolha", COR_SUB, T - 3)
            v = dados.obj.get("versao_dados")
            lbl(f"Programa {VERSAO}" + (f" · Dados: {v}" if v else ""), COR_SUB, T - 3)
        try:
            with open(D("obs_objetivos.txt"), "w", encoding="utf-8") as f:
                f.write("\n".join(obs))
        except OSError:
            pass

    # ---- ações
    def alternar_mover():
        est["mover"] = not est["mover"]
        aplicar_estilo(not est["mover"])
        caixa.configure(highlightbackground="#ffd166" if est["mover"] else "#2b3036")
        desenhar()

    def nota():
        if not est["zona"]:
            return
        root.attributes("-alpha", cfg["opacidade"])
        texto = simpledialog.askstring("Nova nota", f"Nota para {est['zona']}:", parent=root)
        if texto and texto.strip():
            dados.add_nota(est["zona"], texto.strip())
        desenhar()

    def apagar_nota(texto):
        if est["mover"] and messagebox.askyesno("Apagar nota", f"Apagar a nota?\n\n{texto}"):
            dados.remover_nota(est["zona"], texto)
            desenhar()

    def marcar_proximo():
        if est["zona"]:
            for it in dados.itens(est["zona"]):
                if not dados.feito(it["chave"]) and it["tipo"] != "dica":
                    dados.alternar(it["chave"])
                    break
            desenhar()

    def zerar():
        if messagebox.askyesno("Nova campanha", "Zerar tudo que foi marcado como feito?"):
            dados.zerar_progresso()
            desenhar()

    def sair():
        parar.set()
        if bandeja:
            bandeja.stop()
        if keyboard is not None:
            try:
                keyboard.unhook_all()
            except Exception:
                pass
        root.destroy()

    def menu_contexto(e):
        if not est["mover"]:
            return
        m = tk.Menu(root, tearoff=0)
        m.add_command(label="Adicionar nota nesta zona", command=nota)
        m.add_command(label="Resumo do ato (pendências)", command=lambda: acao("resumo_ato"))
        m.add_command(label="Atualizar dados agora", command=lambda: acao("atualizar_dados"))
        m.add_command(label="Zerar progresso (nova campanha)", command=zerar)
        m.add_separator()
        m.add_command(label="Travar posição (sair do modo mover)", command=alternar_mover)
        m.add_command(label="Fechar overlay", command=sair)
        m.tk_popup(e.x_root, e.y_root)

    def em_thread(fn):
        threading.Thread(target=fn, daemon=True).start()

    def acao(nome):
        if nome == "mostrar_ocultar":
            est["visivel"] = not est["visivel"]
        elif nome == "modo_mover":
            alternar_mover()
        elif nome == "nota":
            nota()
        elif nome == "resumo_ato":
            est["resumo"] = not est["resumo"]
            desenhar()
        elif nome == "marcar_proximo":
            marcar_proximo()
        elif nome == "atualizar_dados":
            em_thread(lambda: atualizar_dados(fila, silencioso=False))
        elif nome == "atualizar_programa":
            em_thread(lambda: atualizar_programa(fila, silencioso=False))
        elif nome == "abrir_pasta" and IS_WIN:
            os.startfile(DADOS_DIR)
        elif nome == "zerar":
            zerar()
        elif nome == "autostart":
            iniciar_com_windows(not iniciar_com_windows())
            if bandeja:
                bandeja.update_menu()
        elif nome == "sair":
            sair()

    if keyboard is not None:
        for nome, tecla in cfg["atalhos"].items():
            try:
                keyboard.add_hotkey(tecla, lambda n=nome: fila.put(("atalho", n)))
            except Exception:
                pass

    # ---- laços
    def processar_fila():
        mudou = False
        try:
            while True:
                ev = fila.get_nowait()
                tipo = ev[0]
                if tipo == "area":
                    est["area_id"], est["nivel_area"] = ev[1], ev[2]
                elif tipo == "zona":
                    est["zona"], est["resumo"] = ev[1], False
                    zz = dados.zona(ev[1])
                    if zz:
                        est["ato"] = zz["ato"]
                        est["n_visita"] += 1
                        est["visitas"][norm(zz["zona"])] = est["n_visita"]
                    if (est["area_id"] or "").startswith("G"):  # só zonas de campanha
                        dados.registrar_nova(ev[1], est["area_id"], est["nivel_area"])
                    mudou = True
                elif tipo == "nivel":
                    est["char"], est["nivel_char"] = ev[1], ev[2]
                    mudou = True
                elif tipo == "erro":
                    est["erro"] = ev[1]
                    mudou = True
                elif tipo == "aviso":
                    est["aviso"], est["aviso_ate"] = ev[1], time.time() + 8
                    root.after(8200, desenhar)
                    mudou = True
                elif tipo == "recompensa":
                    texto = ev[1]
                    ult_txt, ult_t = est["ult_recompensa"]
                    est["ult_recompensa"] = (texto, time.time())
                    if texto == ult_txt and time.time() - ult_t < 3:
                        continue  # mesma mensagem repetida
                    r = dados.auto_marcar(texto, est["zona"], est["ato"], est["visitas"])
                    if r:
                        est["aviso"] = f"✔ Concluído: {r[1]['texto']} ({r[0]['zona']})"
                        est["aviso_ate"] = time.time() + 10
                        root.after(10200, desenhar)
                        mudou = True
                elif tipo == "dados_novos":
                    dados.recarregar()
                    mudou = True
                elif tipo == "reiniciar":
                    subprocess.Popen([ev[1], "--apos-atualizacao"], close_fds=True,
                                     creationflags=0x00000008 | 0x00000200)  # DETACHED | NEW_GROUP
                    sair()
                    return
                elif tipo == "atalho":
                    acao(ev[1])
        except queue.Empty:
            pass
        if mudou:
            desenhar()
        root.after(100, processar_fila)

    contador = {"n": 0}

    def laco_visibilidade():
        quer = est["visivel"] and (cfg["sempre_visivel"] or est["mover"] or foco_no_jogo_ou_aqui())
        alpha = cfg["opacidade"] if quer else 0.0
        if alpha != est["alpha"]:
            root.attributes("-alpha", alpha)
            est["alpha"] = alpha
        contador["n"] += 1
        if quer and contador["n"] % 8 == 0:
            manter_no_topo()
        root.after(250, laco_visibilidade)

    root.update_idletasks()
    aplicar_estilo(True)
    # reaplica para o Windows tirar o botão da barra de tarefas
    root.withdraw()
    root.after(50, root.deiconify)
    desenhar()
    processar_fila()
    laco_visibilidade()
    root.protocol("WM_DELETE_WINDOW", sair)
    root.mainloop()


if __name__ == "__main__":
    rodar()
