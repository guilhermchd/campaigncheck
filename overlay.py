"""
Wanderlust — overlay de campanha para Path of Exile 2
------------------------------------------------------
Lê o Client.txt do jogo, descobre em qual zona você está e mostra por cima do
jogo tudo o que é garantido ali (pontos de Weapon Set, buffs, gemas, itens...).

- Roda em segundo plano, com ícone na bandeja do Windows (perto do relógio).
- Atualiza os dados (objetivos.json) direto do repositório no GitHub.
- Atualiza o próprio .exe quando sai uma versão nova (GitHub Releases).

Dados do usuário ficam em %APPDATA%\\WanderlustHelper:
  config.json, progresso.json, notas.json, zonas_novas.json, ids_aprendidos.json,
  objetivos.json (cópia baixada do repositório), icones/, obs_objetivos.txt
"""
import hashlib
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
import urllib.error
import urllib.request
from datetime import datetime

VERSAO = "dev"                      # o GitHub Actions troca pela tag (ex.: v1.2.0)
REPO = "guilhermchd/campaigncheck"   # dono/repositório no GitHub
NOME_APP = "WanderlustHelper"        # pasta de dados, chave do "Iniciar com o Windows"
NOME_EXIBIDO = "Wanderlust Helper"
NOME_EXE = NOME_APP + ".exe"
NOME_ANTIGO = "OverlayCampanhaPoE2"   # nome até a v1.5: migrado sozinho
MUTEX = "Local\\OverlayCampanhaPoE2_mutex"   # mantido: versões antiga e nova não abrem juntas

IS_WIN = sys.platform == "win32"
CONGELADO = getattr(sys, "frozen", False)
PREVIEW = os.environ.get("CAMPAIGNCHECK_PREVIEW")   # só para gerar prints de teste no GitHub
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
_DADOS_ANTIGO = os.path.join(os.environ.get("APPDATA") or BASE, NOME_ANTIGO)
if not os.path.exists(DADOS_DIR) and os.path.isdir(_DADOS_ANTIGO):
    try:
        shutil.copytree(_DADOS_ANTIGO, DADOS_DIR)   # progresso, notas e config vêm junto
    except OSError:
        pass
os.makedirs(DADOS_DIR, exist_ok=True)
EXE_ATUAL = [sys.executable]                     # muda se o .exe for renomeado


def D(nome):
    return os.path.join(DADOS_DIR, nome)


DEFAULT_CONFIG = {
    "client_txt": "",
    "titulo_janela_jogo": "Path of Exile 2",
    "sempre_visivel": False,
    "opacidade": 0.94,
    "escala": 0.75,
    "tamanho_fonte": 11,
    "largura": 380,
    "posicao": [40, 140],
    "atalhos": {
        "mostrar_ocultar": "f2",
        "modo_mover": "f3",
        "nota": "f4",
        "resumo_ato": "f5",
    },
    "padroes_entrada": [r"\] : You have entered (.+?)\.?\s*$"],
    "atualizar_dados": True,
    "atualizar_programa": True,
    "minutos_entre_atualizacoes": 10,
}

# ---- tema "Brasa": ferro escuro + vermelho brasa; cores de item inspiradas no próprio PoE
TIPOS = {
    "pontos": ("★", "#e8b563"),
    "buff": ("✚", "#8fd18a"),
    "res": ("◆", "#7db8f0"),
    "gema": ("◈", "#3cc4bb"),        # verde-água das gemas do PoE
    "suporte": ("◇", "#a5a5ff"),     # azul dos itens mágicos
    "item": ("●", "#e3a35b"),
    "desbloqueio": ("⚒", "#d8d2c8"),
    "escolha": ("⇄", "#e58fb5"),
    "dica": ("ℹ", "#8e8e96"),
    "nota": ("✎", "#f1ece6"),
}
COR_FUNDO = "#111113"
COR_BORDA = "#2e2e33"
COR_ACENTO = "#b8432c"       # faixa do topo
COR_ACENTO_TXT = "#e0694c"
COR_BRASA = "#d4553a"        # caixinha marcada, barra de progresso
COR_OURO = "#e8b563"
COR_TITULO = "#f1ece6"
COR_TEXTO = "#a3a3ab"
COR_SUB = "#8e8e96"
COR_FEITO = "#77777f"
COR_FEITO_SUB = "#66666e"
COR_LINHA = "#18181b"
COR_LINHA_FEITA = "#0b0b0c"
COR_VAZIO = "#2a2a2f"
COR_ERRO = "#ff6b6b"
COR_OBJETIVO = "#d9d0c5"     # objetivo da zona
FONTE_TITULO, FONTE_TEXTO, FONTE_FORTE = "Marcellus SC", "Spectral", "Spectral SemiBold"


def carregar_fontes():
    """Registra as fontes embutidas só para este programa (sem instalar no Windows)."""
    if not IS_WIN:
        return
    pasta = os.path.join(RECURSOS, "fonts")
    try:
        for nome in os.listdir(pasta):
            if nome.lower().endswith((".ttf", ".otf")):
                ctypes.windll.gdi32.AddFontResourceExW(os.path.join(pasta, nome), 0x10, 0)
    except OSError:
        pass


def romano(ato):
    """'Ato 1' -> 'Ato I'."""
    nums = {"1": "I", "2": "II", "3": "III", "4": "IV", "5": "V", "6": "VI"}
    return re.sub(r"\b([1-6])\b", lambda m: nums[m.group(1)], ato or "")


# ----------------------------------------------------------------- utilidades
def norm(s):
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode()
    s = s.casefold().strip()
    s = re.sub(r"^the\s+", "", s)
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def salvar_config(cfg):
    """Grava só o que o usuário mudou: assim, quando um padrão melhora numa versão nova,
    quem já usava o programa recebe a melhoria também."""
    saida = {k: v for k, v in cfg.items()
             if k != "atalhos" and (k not in DEFAULT_CONFIG or v != DEFAULT_CONFIG[k])}
    atalhos = {k: v for k, v in cfg.get("atalhos", {}).items() if DEFAULT_CONFIG["atalhos"].get(k) != v}
    if atalhos:
        saida["atalhos"] = atalhos
    salvar_json("config.json", saida)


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
        h = kernel32.CreateMutexW(None, False, MUTEX)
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
            winreg.SetValueEx(k, NOME_APP, 0, winreg.REG_SZ, f'"{EXE_ATUAL[0]}"')
        else:
            try:
                winreg.DeleteValue(k, NOME_APP)
            except OSError:
                pass
        return ativar


def migrar_exe():
    """OverlayCampanhaPoE2.exe -> WanderlustHelper.exe (o Windows deixa renomear o .exe em uso)."""
    if not (IS_WIN and CONGELADO):
        return
    atual = sys.executable
    if os.path.basename(atual).lower() != (NOME_ANTIGO + ".exe").lower():
        return
    novo = os.path.join(os.path.dirname(atual), NOME_EXE)
    if os.path.exists(novo):
        return
    try:
        os.replace(atual, novo)
        EXE_ATUAL[0] = novo
    except OSError:
        return
    try:                                   # "Iniciar com o Windows" aponta para o nome novo
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, CHAVE_RUN, 0, winreg.KEY_ALL_ACCESS) as k:
            try:
                winreg.QueryValueEx(k, NOME_ANTIGO)
                winreg.DeleteValue(k, NOME_ANTIGO)
                winreg.SetValueEx(k, NOME_APP, 0, winreg.REG_SZ, f'"{novo}"')
            except OSError:
                pass
    except OSError:
        pass


def limpar_versao_antiga():
    if CONGELADO:
        velho = EXE_ATUAL[0] + ".old"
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


def reabrir(exe=None):
    """Abre uma cópia nova do programa (depois de atualizar ou mudar o tamanho).
    No .exe do PyInstaller, a cópia nova NÃO pode herdar as variáveis da atual: senão ela tenta
    usar a pasta temporária _MEIxxxx desta, que é apagada quando esta fecha ("init.tcl")."""
    alvo = [exe] if exe else [sys.executable, os.path.abspath(__file__)]
    env = {k: v for k, v in os.environ.items()
           if not (k.startswith("_PYI_") or k.startswith("_MEI") or k == "TCL_LIBRARY" or k == "TK_LIBRARY")}
    env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
    subprocess.Popen(alvo + ["--apos-atualizacao"], close_fds=True, env=env,
                     creationflags=(0x00000008 | 0x00000200) if IS_WIN else 0)


def atualizar_programa(fila, silencioso=True):
    """Baixa a versão mais nova e reinicia. Só funciona no .exe.
    Usa o VERSAO.txt do repositório e o link direto da release (sem a API do GitHub,
    que tem limite de 60 consultas por hora por IP)."""
    if not CONGELADO:
        if not silencioso:
            fila.put(("aviso", "Atualização do programa só funciona no .exe"))
        return
    try:
        tag = baixar(f"https://raw.githubusercontent.com/{REPO}/main/VERSAO.txt").decode().strip()
        if versao_tupla(tag) <= versao_tupla(VERSAO):
            if not silencioso:
                fila.put(("aviso", f"Você já está na versão mais nova ({VERSAO})"))
            return
        url = f"https://github.com/{REPO}/releases/download/{tag}/{NOME_EXE}"
        try:
            dados = baixar(url, timeout=120)
        except urllib.error.HTTPError as e:
            if e.code == 404:          # a versão acabou de sair e o .exe ainda está sendo gerado
                if not silencioso:
                    fila.put(("aviso", f"Versão {tag} ainda está sendo gerada. Tente em alguns minutos."))
                return
            raise
        if len(dados) < 1_000_000:  # proteção contra download quebrado
            raise RuntimeError("download incompleto")
        try:                        # confere a impressão digital publicada junto com a versão
            esperado = baixar(url + ".sha256").decode().split()[0].lower()
        except urllib.error.HTTPError:
            esperado = None         # versões antigas não publicavam o .sha256
        if esperado and hashlib.sha256(dados).hexdigest() != esperado:
            raise RuntimeError("o arquivo baixado não confere (download corrompido)")
        fila.put(("aviso", f"Instalando versão {tag}…"))
        exe = EXE_ATUAL[0]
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


ICONES_CONHECIDOS = ("Artificer's Orb", "Lesser Jeweller's Orb", "Greater Jeweller's Orb", "Exalted Orb",
                     "Regal Orb", "Lesser Iron Rune", "Greater Iron Rune", "Iron Rune",
                     "Lesser Essence of Insulation", "Lesser Essence of Enhancement")


def nome_icone(it):
    """Nome do item na lista oficial do trade da GGG, para achar o ícone. None = sem ícone."""
    if it.get("icone"):
        return it["icone"]
    if it.get("tipo") == "pontos":
        return "embutido:livro-de-pontos"          # Book of Specialisation (vai junto no .exe)
    t = it.get("texto", "")
    if it.get("tipo") in ("gema", "suporte", "buff"):
        if "Uncut Spirit Gem" in t:
            return "Uncut Spirit Gem (Level 4)"
        if "Uncut Support Gem" in t:
            return "Uncut Support Gem (Level 1)"
        if "Uncut Skill Gem" in t:
            return "Uncut Skill Gem (Level 1)"
    for n in ICONES_CONHECIDOS:
        if n.lower() in t.lower():
            return n
    if "Greater Rune" in t:
        return "Greater Iron Rune"
    return None


def arquivo_icone(nome):
    if nome.startswith("embutido:"):
        return os.path.join(RECURSOS, "icones_embutidos", nome.split(":", 1)[1] + ".png")
    return os.path.join(DADOS_DIR, "icones", re.sub(r"[^a-z0-9]+", "-", nome.lower()).strip("-") + ".png")


def thread_icones(nomes, fila):
    """Baixa do servidor oficial da GGG (o mesmo do site de trade) só os ícones que faltam.
    Ficam guardados em %APPDATA%; nada é distribuído junto com o programa."""
    pasta = os.path.join(DADOS_DIR, "icones")
    os.makedirs(pasta, exist_ok=True)
    faltam = [n for n in nomes if not os.path.exists(arquivo_icone(n))]
    if not faltam:
        return
    cache = os.path.join(pasta, "trade-static.json")
    try:
        if os.path.exists(cache) and time.time() - os.path.getmtime(cache) < 7 * 86400:
            with open(cache, encoding="utf-8") as f:
                static = json.load(f)
        else:
            req = urllib.request.Request("https://www.pathofexile.com/api/trade2/data/static", headers={
                "User-Agent": f"{NOME_APP}/{VERSAO} (github.com/{REPO})"})
            with urllib.request.urlopen(req, timeout=20) as r:
                static = json.loads(r.read().decode("utf-8"))
            with open(cache, "w", encoding="utf-8") as f:
                json.dump(static, f)
        mapa = {e["text"]: e["image"] for c in static.get("result", []) for e in c.get("entries", [])
                if e.get("image") and e.get("text")}
        baixou = False
        for n in faltam:
            img = mapa.get(n)
            if not img:
                continue
            url = img if img.startswith("http") else "https://web.poecdn.com" + img
            dados = baixar(url, timeout=20)
            with open(arquivo_icone(n), "wb") as f:
                f.write(dados)
            baixou = True
        if baixou:
            fila.put(("icones",))
    except Exception:
        pass        # sem internet: o overlay segue com as bolinhas coloridas


def thread_atualizacoes(cfg, fila, parar):
    if cfg.get("atualizar_programa", True):
        atualizar_programa(fila)
    while not parar.is_set():
        if cfg.get("atualizar_dados", True):
            atualizar_dados(fila)
        parar.wait(max(1, cfg.get("minutos_entre_atualizacoes", 10)) * 60)


# --------------------------------------------------------------- leitura do log
class LogParser:
    """Transforma linhas do Client.txt em eventos. Guarda estado (sessão do jogo)."""
    RE_PID = re.compile(r"\[\w+ Client (\d+)\]")
    RE_GERA = re.compile(r'Generating level (\d+) area "([^"]+)"')
    RE_CENA = re.compile(r"\[SCENE\] Set Source \[(.+?)\]\s*$")
    RE_IGNORAR = re.compile(r"^\(.*\)$|^(Act|Ato) \d+$|^Interl[uú]d|^Atlas$", re.I)
    # Inglês (confirmado no log) e português (provável — conferir num log em PT-BR)
    RE_NIVEL = re.compile(r"\] : (\S+) \(([^)]+)\) (?:is now level|(?:agora )?(?:est[aá] )?(?:no|subiu para o) n[ií]vel) (\d+)")
    RE_RECEBEU = re.compile(r"\] : (\S+) (?:has received|recebeu) (.+?)\.?\s*$")
    RE_VOCE = re.compile(r"\] : (?:You have received|Voc[eê] recebeu) (.+?)\.?\s*$")
    RE_COLCHETE = re.compile(r"\[(?:[^|\]]*\|)?([^\]]+)\]")
    # "Fulano has joined/left the area" só aparece para OUTROS jogadores (grupo): o nível e as
    # recompensas deles não podem ser confundidos com os do seu personagem
    RE_OUTRO = re.compile(r"\] : (\S+) (?:has (?:joined|left) the area|(?:entrou n|saiu d)a [aá]rea)")

    def __init__(self, padroes):
        self.re_entrada = [re.compile(p) for p in padroes]
        self.pid = None
        self.outros = set()

    def feed(self, linha):
        evs = []
        m = self.RE_PID.search(linha)
        if m and m.group(1) != self.pid:
            self.pid = m.group(1)
            evs.append(("sessao",))                    # jogo reaberto
        if "] : " not in linha and "[SCENE]" not in linha \
                and "Generating level" not in linha and "login" not in linha:
            return evs
        ts = linha[:19]
        if "Async connecting to" in linha and "login" in linha:
            return evs + [("sessao",)]                 # voltou à seleção de personagem
        m = self.RE_GERA.search(linha)
        if m:
            return evs + [("area", m.group(2), int(m.group(1)))]
        m = self.RE_CENA.search(linha)
        if m:
            nome = m.group(1).strip()
            return evs + ([] if self.RE_IGNORAR.match(nome) else [("zona", nome)])
        m = self.RE_OUTRO.search(linha)
        if m:
            self.outros.add(m.group(1))
            return evs
        m = self.RE_NIVEL.search(linha)
        if m:
            if m.group(1) in self.outros:
                return evs
            return evs + [("personagem", m.group(1)),
                          ("nivel", m.group(1), int(m.group(3)), m.group(2))]
        m = self.RE_VOCE.search(linha)          # antes do RE_RECEBEU ("Você recebeu")
        if m:
            return evs + [("recompensa", self.RE_COLCHETE.sub(r"\1", m.group(1)), ts)]
        m = self.RE_RECEBEU.search(linha)
        if m:
            if m.group(1) in self.outros:
                return evs
            return evs + [("personagem", m.group(1)),
                          ("recompensa", self.RE_COLCHETE.sub(r"\1", m.group(2)), ts)]
        for r in self.re_entrada:
            m = r.search(linha)
            if m:
                return evs + [("zona", m.group(1).strip())]
        return evs


def thread_log(caminho, fila, parser, parar):
    # 1) lê o histórico inteiro (reconstrói o progresso de cada personagem)
    pos = 0
    try:
        evs = []
        with open(caminho, "rb") as f:
            for bruto in f:
                if not bruto.endswith(b"\n"):
                    break                              # linha ainda sendo escrita
                pos += len(bruto)
                evs.extend(parser.feed(bruto.decode("utf-8", "ignore")))
        fila.put(("historico", evs))
    except OSError as e:
        fila.put(("historico", []))
        fila.put(("erro", f"Não consegui ler o Client.txt: {e}"))

    # 2) acompanha ao vivo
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
SEM_NOME = "?"


class Dados:
    """Objetivos + progresso por personagem.

    Progresso efetivo de um item = (automático do log OU marcado à mão) E NÃO desmarcado.
    O automático é recalculado do Client.txt toda vez que o programa abre."""

    def __init__(self):
        self.auto = {}                    # personagem -> set(chaves)  (não é salvo)
        self.ao_vivo = False              # False enquanto relê o histórico do log
        self.ctx = {"zona": None, "ato": None, "visitas": {}, "n": 0,
                    "seg_char": None, "pendentes": []}
        self.classe = {}                  # personagem -> classe ou ascensão (do "is now level")
        self.vistos = set()               # todos os personagens que apareceram no log
        self.visitados = {}               # personagem -> zonas da campanha por onde já passou
        self.recarregar()

    # ---- arquivos
    def recarregar(self):
        self.obj, self.erro = carregar_json("objetivos.json", {"zonas": []})
        self.notas, _ = carregar_json("notas.json", {})
        self.novas, _ = carregar_json("zonas_novas.json", {})
        prog, _ = carregar_json("progresso.json", {})
        if "personagens" not in prog:                       # formato antigo (v1.0/v1.1)
            antigos = set(prog.get("feitos", [])) - set(prog.get("auto", []))
            prog = {"versao": 2, "atual": None,
                    "personagens": {SEM_NOME: {"manual": sorted(antigos)}} if antigos else {}}
        self.prog = prog
        self.aprendidos, _ = carregar_json("ids_aprendidos.json", {})
        self.indice = {}
        self.indice_id = {}               # código interno da área (igual em todo idioma) -> zona
        for z in self.obj.get("zonas", []):
            for nome in [z.get("zona", "")] + z.get("aliases", []):
                self.indice[norm(nome)] = z
            for i in z.get("ids", []):
                self.indice_id[i] = z
        for i, nome in self.aprendidos.items():
            z = self.zona(nome)
            if z and i not in self.indice_id:
                self.indice_id[i] = z
        self.migrar_chaves()

    # ---- chaves fixas: o progresso fica preso ao "id" do item, não ao texto
    @staticmethod
    def id_zona(z):
        return z.get("id") or norm(z["zona"])

    def chave_item(self, z, it):
        return f"{self.id_zona(z)}|{it.get('id') or it['texto']}"

    def migrar_chaves(self):
        """Converte marcações antigas (zona|texto do item) para o id fixo. Também cobre textos
        listados em "antigos", para quando um id for trocado sem querer."""
        mapa, prefixos = {}, {}
        for z in self.obj.get("zonas", []):
            velha, nova = norm(z["zona"]), self.id_zona(z)
            if velha != nova:
                prefixos[f"{velha}|nota|"] = f"{nova}|nota|"
            for it in z.get("itens", []):
                for t in [it["texto"]] + it.get("antigos", []):
                    antiga = f"{velha}|{t}"
                    if antiga != self.chave_item(z, it):
                        mapa.setdefault(antiga, []).append(self.chave_item(z, it))

        def trocar(lista):
            saida = []
            for c in lista:
                if c in mapa:
                    saida += mapa[c]
                    continue
                p = next((p for p in prefixos if c.startswith(p)), None)
                saida.append(prefixos[p] + c[len(p):] if p else c)
            return sorted(set(saida))

        mudou = False
        for r in self.prog.get("personagens", {}).values():
            for k in ("manual", "desmarcados"):
                if k in r:
                    novo = trocar(r[k])
                    if novo != sorted(set(r[k])):
                        r[k], mudou = novo, True
        notas_por_zona = {norm(z["zona"]): self.id_zona(z) for z in self.obj.get("zonas", [])}
        for velha in list(self.notas):
            nova = notas_por_zona.get(velha)
            if nova and nova != velha:
                atual = self.notas.setdefault(nova, {"zona": self.notas[velha].get("zona"), "notas": []})
                for t in self.notas.pop(velha).get("notas", []):
                    if t not in atual["notas"]:
                        atual["notas"].append(t)
                salvar_json("notas.json", self.notas)
        if mudou:
            self.salvar()

    def resolver(self, nome, area_id):
        """Nome canônico (inglês) da zona. Tenta pelo código da área primeiro, que funciona
        com o jogo em qualquer idioma; depois pelo nome. Aprende códigos novos sozinho."""
        z = self.indice_id.get(area_id) if area_id else None
        if z:
            return z["zona"]
        z = self.zona(nome)
        if z and area_id and area_id[:1] in "GP" and area_id not in self.aprendidos:
            self.aprendidos[area_id] = z["zona"]
            self.indice_id[area_id] = z
            if self.ao_vivo:
                salvar_json("ids_aprendidos.json", self.aprendidos)
        return z["zona"] if z else nome

    def salvar(self):
        salvar_json("progresso.json", self.prog)

    # ---- personagens
    @property
    def atual(self):
        return self.prog.get("atual")

    def reg(self, char=None):
        char = char or self.atual or SEM_NOME
        r = self.prog["personagens"].setdefault(char, {})
        for k in ("manual", "desmarcados"):
            r.setdefault(k, [])
        r.setdefault("reset_em", None)
        return r

    def personagens(self):
        nomes = self.vistos | set(self.auto) | set(self.prog["personagens"])
        nomes.discard(SEM_NOME)
        return sorted(nomes, key=str.casefold)

    def definir_atual(self, char):
        """Retorna True se mudou."""
        if not char or char == self.atual:
            return False
        self.prog["atual"] = char
        if self.ao_vivo:
            self.mesclar_sem_nome()
            self.salvar()
        return True

    def mesclar_sem_nome(self):
        """Marcas feitas antes de saber o personagem vão para o personagem atual."""
        if not self.atual:
            return
        sem = self.prog["personagens"].pop(SEM_NOME, None)
        if sem:
            r = self.reg(self.atual)
            r["manual"] = sorted(set(r["manual"]) | set(sem.get("manual", [])))
            r["desmarcados"] = sorted(set(r["desmarcados"]) | set(sem.get("desmarcados", [])))

    def fim_historico(self):
        self.ao_vivo = True
        self.mesclar_sem_nome()
        self.salvar()
        salvar_json("ids_aprendidos.json", self.aprendidos)

    def resetar(self, char=None, ts=None):
        r = self.reg(char)
        r["manual"], r["desmarcados"] = [], []
        r["reset_em"] = ts or datetime.now().strftime("%Y/%m/%d %H:%M:%S")
        self.auto[char or self.atual or SEM_NOME] = set()
        self.salvar()

    # ---- zonas e itens
    def zona(self, nome):
        return self.indice.get(norm(nome))

    def _chave_zona(self, nome):
        z = self.zona(nome)
        return (self.id_zona(z) if z else norm(nome)), z

    PRIORIDADE = {"pontos": 0, "buff": 0, "res": 0, "escolha": 0, "desbloqueio": 1,
                  "gema": 2, "suporte": 2, "item": 3, "dica": 4, "nota": 5}

    def itens(self, nome):
        """Itens da zona: obrigatórios antes dos opcionais; dentro de cada grupo, bônus permanentes,
        desbloqueios, gemas, itens e dicas."""
        saida = []
        chave_z, z = self._chave_zona(nome)
        if z:
            for it in z.get("itens", []):
                saida.append(dict(it, chave=self.chave_item(z, it)))
        for txt in self.notas.get(chave_z, {}).get("notas", []):
            saida.append({"tipo": "nota", "texto": txt, "como": "",
                          "chave": f"{chave_z}|nota|{txt}"})
        saida.sort(key=lambda it: (bool(it.get("opcional")), self.PRIORIDADE.get(it.get("tipo"), 3)))
        return saida

    def zonas_do_ato(self, ato):
        return [z for z in self.obj.get("zonas", []) if z.get("ato") == ato]

    # ---- progresso
    def feito(self, chave, char=None):
        char = char or self.atual or SEM_NOME
        r = self.reg(char)
        return (chave in self.auto.get(char, ()) or chave in r["manual"]) \
            and chave not in r["desmarcados"]

    def feito_auto(self, chave):
        char = self.atual or SEM_NOME
        r = self.reg(char)
        return chave in self.auto.get(char, ()) and chave not in r["manual"] \
            and chave not in r["desmarcados"]

    def alternar(self, chave):
        char = self.atual or SEM_NOME
        r = self.reg(char)
        if self.feito(chave):
            if chave in r["manual"]:
                r["manual"].remove(chave)
            if chave in self.auto.get(char, ()):
                r["desmarcados"].append(chave)
        else:
            if chave in r["desmarcados"]:
                r["desmarcados"].remove(chave)
            if chave not in self.auto.get(char, ()):
                r["manual"].append(chave)
        self.salvar()

    def proximo(self, zona_atual):
        """Próximo item pendente na ordem da campanha (ordem do objetivos.json).
        Retorna ("frente"|"atras", zona, item) ou None. "atras" = ficou para trás."""
        ato = self.ctx["ato"]
        if not ato:
            return None
        zs = self.zonas_do_ato(ato)
        z_at = self.zona(zona_atual) if zona_atual else None
        if z_at in zs:
            idx = zs.index(z_at)
        else:                              # na cidade: usa a última zona visitada do ato
            vis = [(self.ctx["visitas"].get(norm(z["zona"]), -1), i) for i, z in enumerate(zs)]
            idx = max(vis)[1] if vis and max(vis)[0] >= 0 else -1

        def pendente(z):
            for it in self.itens(z["zona"]):
                if it["tipo"] not in ("dica", "nota") and not it.get("opcional") \
                        and not self.feito(it["chave"]):
                    return it
            return None
        for z in zs[idx + 1:]:
            it = pendente(z)
            if it:
                return ("frente", z, it)
        for z in zs[:max(idx, 0)]:
            it = pendente(z)
            if it:
                return ("atras", z, it)
        return None

    def destino(self, z_cidade):
        """Na cidade: próxima zona da rota do ato depois da mais avançada já visitada."""
        rota = [z for z in self.zonas_do_ato(z_cidade["ato"]) if not z.get("cidade")]
        vis = self.visitados.get(self.atual or SEM_NOME, set())
        feitos = [i for i, z in enumerate(rota) if norm(z["zona"]) in vis]
        inicio = max(feitos) + 1 if feitos else 0
        return rota[inicio] if inicio < len(rota) else None

    def contagem_ato(self, ato):
        total = feitos = 0
        for z in self.zonas_do_ato(ato):
            for it in self.itens(z["zona"]):
                if it["tipo"] in ("dica", "nota"):
                    continue
                total += 1
                feitos += self.feito(it["chave"])
        return feitos, total

    # ---- leitura de eventos do log (histórico e ao vivo)
    def evento(self, ev):
        """Processa um evento do log. Retorna (tipo, info) quando algo visível acontece."""
        c = self.ctx
        tipo = ev[0]
        if tipo == "area":
            c["area_id"] = ev[1]
        elif tipo == "sessao":
            c["seg_char"], c["pendentes"] = None, []
        elif tipo == "nivel":
            self.classe[ev[1]] = ev[3]
        elif tipo == "zona":
            c["zona"] = self.resolver(ev[1], c.get("area_id"))
            z = self.zona(c["zona"])
            if z:
                quem = c["seg_char"] or self.atual or SEM_NOME
                self.visitados.setdefault(quem, set()).add(norm(z["zona"]))
                c["ato"] = z["ato"]
                c["n"] += 1
                c["visitas"][norm(z["zona"])] = c["n"]
        elif tipo == "personagem":
            nome = ev[1]
            c["seg_char"] = nome
            self.vistos.add(nome)
            for texto, ts, zona, ato in c["pendentes"]:   # recompensas antes do nome aparecer
                self._aplicar(nome, texto, ts, zona, ato)
            c["pendentes"] = []
            if self.definir_atual(nome):
                return ("troca", nome)
        elif tipo == "recompensa":
            texto, ts = ev[1], ev[2]
            # nome ainda não apareceu nesta sessão: vale o último personagem conhecido
            alvo = c["seg_char"] or self.atual
            if alvo:
                r = self._aplicar(alvo, texto, ts, c["zona"], c["ato"])
                if r:
                    return ("auto", r)
            else:
                c["pendentes"].append((texto, ts, c["zona"], c["ato"]))
        return None

    def _aplicar(self, char, texto, ts, zona_atual, ato_atual):
        """Marca o item pendente cuja regra 'detectar' bate com a recompensa recebida.
        Preferência: zona atual > mesmo ato > zona visitada mais recentemente > ordem."""
        reset = self.reg(char)["reset_em"] if char in self.prog["personagens"] else None
        if reset and ts and ts < reset:
            return None
        z_atual = self.zona(zona_atual) if zona_atual else None
        visitas = self.ctx["visitas"]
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
                chave = self.chave_item(z, it)
                if chave in self.auto.get(char, ()):
                    continue
                nota = (z is z_atual, z.get("ato") == ato_atual,
                        visitas.get(norm(z["zona"]), -1), -ordem)
                candidatos.append((nota, z, it, chave))
        if not candidatos:
            return None
        _, z, it, chave = max(candidatos, key=lambda x: x[0])
        self.auto.setdefault(char, set()).add(chave)
        return z, it

    # ---- notas / zonas novas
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


# ------------------------------------------------------------ ícone da bandeja
def criar_bandeja(fila, dados, cfg):
    try:
        import pystray
        from PIL import Image
    except Exception:
        return None
    try:
        img = Image.open(os.path.join(RECURSOS, "icone.ico"))
    except Exception:
        img = Image.new("RGB", (64, 64), "#ffd166")

    def acao(*args):
        return lambda *_: fila.put(("atalho",) + args)

    def menu_personagens():
        nomes = dados.personagens()
        if not nomes:
            yield pystray.MenuItem("(nenhum encontrado no log ainda)", None, enabled=False)
        for n in nomes:
            yield pystray.MenuItem(n, acao("escolher_char", n), radio=True,
                                   checked=lambda _i, n=n: dados.atual == n)

    menu = pystray.Menu(
        pystray.MenuItem(f"{NOME_EXIBIDO} ({VERSAO})", None, enabled=False),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("Mostrar / ocultar (F2)", acao("mostrar_ocultar"), default=True),
        pystray.MenuItem("Modo mover (F3)", acao("modo_mover")),
        pystray.MenuItem("Resumo do ato (F5)", acao("resumo_ato")),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("Tamanho", pystray.Menu(*[
            pystray.MenuItem(rot, acao("tamanho", v), radio=True,
                             checked=lambda _i, v=v: abs(float(cfg.get("escala", 0.75)) - v) < 0.01)
            for rot, v in (("Normal (100%)", 1.0), ("Compacto (85%)", 0.85),
                           ("Pequeno (75%)", 0.75), ("Mínimo (65%)", 0.65))])),
        pystray.MenuItem("Personagem", pystray.Menu(menu_personagens)),
        pystray.MenuItem("Resetar progresso do personagem atual", acao("zerar")),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("Reportar erro / dar sugestão", acao("reportar")),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("Atualizar dados agora", acao("atualizar_dados")),
        pystray.MenuItem("Verificar nova versão", acao("atualizar_programa")),
        pystray.MenuItem("Abrir pasta de dados", acao("abrir_pasta")),
        pystray.MenuItem("Iniciar com o Windows", acao("autostart"),
                         checked=lambda _i: iniciar_com_windows(), visible=CONGELADO),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("Sair", acao("sair")),
    )
    icone = pystray.Icon(NOME_APP, img, NOME_EXIBIDO, menu)
    threading.Thread(target=icone.run, daemon=True).start()
    return icone


# ------------------------------------------------------------------ janela
def rodar():
    if not PREVIEW and ja_esta_rodando(esperar=15 if "--apos-atualizacao" in sys.argv else 0):
        if IS_WIN and "--apos-atualizacao" not in sys.argv:
            ctypes.windll.user32.MessageBoxW(
                None, f"O {NOME_EXIBIDO} já está aberto.\n\nProcure o ícone da sandália na bandeja, "
                "perto do relógio (talvez dentro da setinha ^). O overlay aparece sozinho quando "
                "o Path of Exile 2 estiver em primeiro plano.", NOME_EXIBIDO, 0x40)
        return
    migrar_exe()
    limpar_versao_antiga()
    preparar_pasta_dados()

    import tkinter as tk
    from tkinter import filedialog, messagebox, simpledialog

    cfg, _ = carregar_json("config.json", {})
    cfg.pop("fonte", None)                     # opção antiga, sem uso
    cfg = {**DEFAULT_CONFIG, **cfg,
           "atalhos": {**DEFAULT_CONFIG["atalhos"], **cfg.get("atalhos", {})}}
    if cfg.get("opacidade") == 0.88:          # padrão antigo: o fundo atrapalhava a leitura
        cfg["opacidade"] = DEFAULT_CONFIG["opacidade"]
    cfg["atalhos"].pop("marcar_proximo", None)   # F6 saiu: marcava itens sem querer

    carregar_fontes()
    root = tk.Tk()
    root.title(NOME_EXIBIDO)
    try:                               # nosso ícone em vez da pena do Tk (inclui as janelinhas de nota)
        root.iconbitmap(default=os.path.join(RECURSOS, "icone.ico"))
    except tk.TclError:
        pass
    root.withdraw()

    caminho = PREVIEW or cfg.get("client_txt")
    if not caminho or not os.path.isfile(caminho):
        caminho = next((c for c in candidatos_client_txt() if os.path.isfile(c)), "")
    if not caminho:
        messagebox.showinfo(NOME_EXIBIDO, "Não achei o Client.txt automaticamente.\n"
                            "Selecione: pasta do jogo > logs > Client.txt")
        caminho = filedialog.askopenfilename(title="Selecione o Client.txt",
                                             filetypes=[("Client.txt", "Client.txt"), ("Todos", "*.*")])
        if not caminho:
            return
    cfg["client_txt"] = caminho
    salvar_config(cfg)

    dados = Dados()
    fila = queue.Queue()
    parar = threading.Event()
    threading.Thread(target=thread_log, daemon=True,
                     args=(caminho, fila, LogParser(cfg["padroes_entrada"]), parar)).start()
    nomes_icones = sorted({n for z in dados.obj.get("zonas", []) for it in z.get("itens", [])
                           if (n := nome_icone(it)) and not n.startswith("embutido:")})
    threading.Thread(target=thread_icones, daemon=True, args=(nomes_icones, fila)).start()
    if PREVIEW:
        cfg["sempre_visivel"] = True
        if os.environ.get("CAMPAIGNCHECK_ESCALA"):          # prints em vários tamanhos
            cfg["escala"] = float(os.environ["CAMPAIGNCHECK_ESCALA"])
            cfg["opacidade"] = 1.0
        bandeja = None
    else:
        threading.Thread(target=thread_atualizacoes, daemon=True, args=(cfg, fila, parar)).start()
        bandeja = criar_bandeja(fila, dados, cfg)

    est = {"zona": None, "area_id": None, "nivel_area": None, "nivel_char": None,
           "mover": False, "visivel": True, "resumo": False, "alpha": None, "erro": None,
           "aviso": None, "aviso_ate": 0, "carregando": True, "atravessa": None,
           "ult_recompensa": ("", 0.0)}
    caixinhas = []   # widgets clicáveis (☐) — só eles recebem clique

    root.overrideredirect(True)
    root.attributes("-topmost", True)
    root.configure(bg=COR_BORDA)
    px, py = cfg["posicao"]
    if IS_WIN:
        vx, vy = user32.GetSystemMetrics(76), user32.GetSystemMetrics(77)      # área de todos os monitores
        vw, vh = user32.GetSystemMetrics(78), user32.GetSystemMetrics(79)
        if not (vx <= px < vx + vw - 50 and vy <= py < vy + vh - 50):
            px, py = DEFAULT_CONFIG["posicao"]
    root.geometry(f"+{px}+{py}")
    escala = max(0.5, float(cfg.get("escala", 1.0)) * cfg["tamanho_fonte"] / 11)

    def e(n):
        """Medida em px multiplicada pela escala do overlay (tamanho na bandeja)."""
        return max(1, round(n * escala))

    faixa = tk.Frame(root, bg=COR_ACENTO, height=e(3))
    faixa.pack(fill="x")
    caixa = tk.Frame(root, bg=COR_FUNDO, padx=e(20), pady=e(12))
    caixa.pack(fill="both", expand=True, padx=1, pady=(0, 1))
    root.deiconify()

    import tkinter.font as tkfont
    familias = set(tkfont.families(root))
    W = e(max(int(cfg["largura"]), 380))       # largura do texto: cabe um nick de 23 letras

    logo_img = None
    try:                                         # silhueta dourada do logo para o cabeçalho
        from PIL import Image, ImageTk
        lado = round(22 * escala)
        logo_img = ImageTk.PhotoImage(
            Image.open(os.path.join(RECURSOS, "logo", "wanderlust-silhueta.png")).convert("RGBA")
            .resize((lado, lado), Image.LANCZOS), master=root)
    except Exception:
        pass

    def fonte(tipo, px, *estilo):
        fam = {"titulo": FONTE_TITULO, "texto": FONTE_TEXTO, "forte": FONTE_FORTE}[tipo]
        if fam not in familias:                  # sem a fonte embutida: algo parecido
            fam = "Georgia"
            if tipo == "forte":
                estilo = ("bold",) + estilo
        return (fam, -round(px * escala)) + estilo

    # ---- estilo da janela no Windows
    def hwnd():
        # a janela de nível mais alto que o Windows enxerga (é ela que ganha botão na barra)
        return user32.GetAncestor(root.winfo_id(), 2)          # GA_ROOT

    GWL_EXSTYLE = -20
    LAYERED, TRANSP, TOOLWIN, APPWIN, NOACTIVATE = 0x80000, 0x20, 0x80, 0x40000, 0x08000000

    def aplicar_estilo(atravessa):
        """atravessa=True: cliques passam para o jogo. Nunca rouba o foco do jogo."""
        if est["atravessa"] == atravessa:
            return
        est["atravessa"] = atravessa
        if not IS_WIN:
            return
        h = hwnd()
        estilo = (user32.GetWindowLongW(h, GWL_EXSTYLE) | LAYERED | TOOLWIN) & ~APPWIN
        estilo = estilo | TRANSP if atravessa else estilo & ~TRANSP
        estilo = estilo & ~NOACTIVATE if est["mover"] else estilo | NOACTIVATE
        user32.SetWindowLongW(h, GWL_EXSTYLE, estilo)

    def definir_alpha(a):
        """Transparência direto pelo Windows. O "-alpha" do Tk regrava o estilo da janela
        e apagava o clique-atravessa e o "fora da barra de tarefas"."""
        if IS_WIN:
            user32.SetLayeredWindowAttributes(hwnd(), 0, int(max(0.0, min(1.0, a)) * 255), 2)
        else:
            root.attributes("-alpha", a)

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

    # ---- arrastar (modo mover)
    arrasto = {}

    def ini_arrasto(e):
        arrasto["x"], arrasto["y"] = e.x_root - root.winfo_x(), e.y_root - root.winfo_y()

    def mover(e):
        if est["mover"] and arrasto:
            root.geometry(f"+{e.x_root - arrasto['x']}+{e.y_root - arrasto['y']}")

    def fim_arrasto(_e):
        if est["mover"]:
            cfg["posicao"] = [root.winfo_x(), root.winfo_y()]
            salvar_config(cfg)

    def ligar(w):
        for b, fn in (("<ButtonPress-1>", ini_arrasto), ("<B1-Motion>", mover),
                      ("<ButtonRelease-1>", fim_arrasto), ("<Button-3>", menu_contexto)):
            w.bind(b, fn, add="+")

    # ---- desenho
    def lbl(texto, cor, fnt, pai=None, wrap=None, bg=COR_FUNDO, lado=None, **pack):
        w = tk.Label(pai or caixa, text=texto, fg=cor, bg=bg, font=fnt, justify="left",
                     anchor="w", wraplength=wrap if wrap is not None else W, padx=0, pady=0)
        if lado:
            w.pack(side=lado, anchor=pack.pop("anchor", "w"), **pack)
        else:
            w.pack(fill="x", anchor="w", **pack)
        ligar(w)
        return w

    def quadro(pai=None, bg=COR_FUNDO, **pack):
        f = tk.Frame(pai or caixa, bg=bg)
        f.pack(fill="x", anchor="w", **pack)
        ligar(f)
        return f

    icones_tk = {}

    def icone(it):
        """Ícone oficial do item (se já baixado), no tamanho do overlay."""
        n = nome_icone(it)
        if not n:
            return None
        if n not in icones_tk:
            try:
                from PIL import Image, ImageTk
                im = Image.open(arquivo_icone(n)).convert("RGBA")
                im.thumbnail((e(24), e(24)), Image.LANCZOS)
                icones_tk[n] = ImageTk.PhotoImage(im, master=root)
            except Exception:
                return None
        return icones_tk[n]

    def caixinha(pai, bg, feito, cor, chave, texto_nota=None):
        k = escala
        c = tk.Canvas(pai, width=e(20), height=e(20), bg=bg, highlightthickness=0, cursor="hand2")
        c.pack(side="left", anchor="n", padx=(0, e(10)), pady=(e(2), 0))
        if feito:
            c.create_oval(2 * k, 2 * k, 18 * k, 18 * k, fill=COR_BRASA, outline=COR_BRASA)
            c.create_line(6 * k, 10.5 * k, 9 * k, 13.5 * k, 14.5 * k, 7 * k, fill=COR_FUNDO,
                          width=max(1.5, 2 * k))
        else:
            c.create_oval(3 * k, 3 * k, 17 * k, 17 * k, outline=cor, width=max(1.2, 1.6 * k))
        c.bind("<Button-1>", lambda _e: (dados.alternar(chave), desenhar()))
        if texto_nota is not None:
            c.bind("<Button-3>", lambda _e: apagar_nota(texto_nota))
        caixinhas.append(c)

    def linha_item(it):
        _icone, cor = TIPOS.get(it.get("tipo"), ("•", COR_TITULO))
        feito = dados.feito(it["chave"])
        bg = COR_LINHA_FEITA if feito else COR_LINHA
        linha = quadro(bg=bg, pady=(0, e(3)))
        linha.configure(padx=e(10), pady=e(6))
        caixinha(linha, bg, feito, cor, it["chave"], it["texto"] if it["tipo"] == "nota" else None)
        img = icone(it)
        if img:
            li = tk.Label(linha, image=img, bg=bg, bd=0)
            li.pack(side="left", anchor="n", padx=(0, e(6)))
            ligar(li)
        corpo = tk.Frame(linha, bg=bg)
        corpo.pack(side="left", fill="x", expand=True)
        ligar(corpo)
        topo = tk.Frame(corpo, bg=bg)
        topo.pack(fill="x", anchor="w")
        ligar(topo)
        larg = W - e(60)
        if feito:
            lbl(it["texto"], COR_FEITO, fonte("texto", 15, "overstrike"), topo, larg, bg, lado="left")
        else:
            reserva = (e(24) if it.get("conferir") else 0) + (e(62) if it.get("opcional") else 0)
            lbl(it["texto"], cor, fonte("forte", 15), topo, larg - reserva, bg, lado="left")
            if it.get("opcional"):
                lbl("(Opcional)", COR_SUB, fonte("texto", 11, "italic"), topo, 0, bg, lado="left",
                    padx=(e(6), 0), pady=(e(3), 0), anchor="n")
            if it.get("conferir"):
                q = lbl("?", COR_ACENTO_TXT, fonte("texto", 11), topo, 0, bg, lado="left",
                        padx=(e(6), 0), pady=(e(3), 0), anchor="n")
                q.configure(padx=e(5), highlightthickness=1, highlightbackground="#6b2a1d")
        como = it.get("como") or ""
        if feito and dados.feito_auto(it["chave"]):
            como = (como + " · " if como else "") + "detectado automaticamente"
        if como:
            lbl(como, COR_FEITO_SUB if feito else COR_TEXTO, fonte("texto", 12, "italic"),
                corpo, larg, bg)
        return ("✔ " if feito else "☐ ") + it["texto"] + (" (Opcional)" if it.get("opcional") else "")

    def texto_rico(pai, texto, cor, fnt, cor_nome=COR_OURO):
        """Texto com quebra de linha em que {Nomes} (bosses, itens, NPCs, zonas) mudam de cor."""
        t = tk.Text(pai, wrap="word", bd=0, highlightthickness=0, bg=COR_FUNDO, fg=cor, font=fnt,
                    width=1, height=1, padx=0, pady=0, cursor="arrow", takefocus=0,
                    exportselection=0, selectbackground=COR_FUNDO, inactiveselectbackground=COR_FUNDO,
                    selectforeground=cor)
        t.tag_configure("nome", foreground=cor_nome)
        for parte in re.split(r"(\{[^{}]*\})", texto):
            if parte.startswith("{") and parte.endswith("}"):
                t.insert("end", parte[1:-1], "nome")
            elif parte:
                t.insert("end", parte)
        t.configure(state="disabled")
        t.pack(side="left", fill="x", expand=True)
        ligar(t)

        def ajustar(_e=None):
            """Altura = número de linhas depois da quebra; refeito quando a largura muda."""
            try:
                n = t.count("1.0", "end", "displaylines")   # até depois do fim = total de linhas
                n = n[0] if isinstance(n, (tuple, list)) else n
                n = max(1, int(n or 1))
                if int(t.cget("height")) != n:
                    t.configure(height=n)
            except (tk.TclError, ValueError):
                pass
        t.bind("<Configure>", ajustar, add="+")
        root.after(1, ajustar)
        return t

    def objetivo(z, texto=None, sub=None):
        """Objetivo principal da zona, logo abaixo do título."""
        f = quadro(pady=(e(4), 0))
        k = escala
        c = tk.Canvas(f, width=e(14), height=e(18), bg=COR_FUNDO, highlightthickness=0)
        c.pack(side="left", anchor="n", pady=(e(2), 0))
        ligar(c)
        c.create_polygon(7 * k, 3 * k, 12 * k, 9 * k, 7 * k, 15 * k, 2 * k, 9 * k, fill=COR_ACENTO_TXT,
                         outline="")
        texto = (texto or z["objetivo"]) + ("  (?)" if z.get("objetivo_conferir") and not sub else "")
        tk.Frame(f, bg=COR_FUNDO, width=e(6)).pack(side="left")
        corpo = tk.Frame(f, bg=COR_FUNDO)
        corpo.pack(side="left", fill="x", expand=True)
        ligar(corpo)
        linha1 = tk.Frame(corpo, bg=COR_FUNDO)
        linha1.pack(fill="x")
        texto_rico(linha1, texto, COR_OBJETIVO, fonte("texto", 14))
        if sub:
            linha2 = tk.Frame(corpo, bg=COR_FUNDO)
            linha2.pack(fill="x")
            texto_rico(linha2, sub, COR_SUB, fonte("texto", 12, "italic"), cor_nome="#c9a96e")

    def proximo_passo(zona, z):
        px = dados.proximo(zona)
        f = quadro(pady=(e(10), 0))
        if not px:
            if z:
                lbl(f"✔ {romano(z['ato'])} completo", COR_OURO, fonte("forte", 14), f)
            return None
        lado, pz, pit = px
        cor_seta = COR_ACENTO_TXT if lado == "frente" else "#ffb703"
        lbl("Próxima recompensa" if lado == "frente" else "Ficou pra trás",
            COR_SUB if lado == "frente" else "#ffb703", fonte("texto", 11))
        f = quadro()
        k = escala
        c = tk.Canvas(f, width=e(24), height=e(14), bg=COR_FUNDO, highlightthickness=0)
        c.pack(side="left", anchor="n", pady=(e(4), 0))
        ligar(c)
        c.create_line(1 * k, 7 * k, 17 * k, 7 * k, fill=cor_seta, width=max(1.2, 1.6 * k))
        c.create_line(12 * k, 2 * k, 17 * k, 7 * k, 12 * k, 12 * k, fill=cor_seta, width=max(1.2, 1.6 * k))
        nome = f"{pz['zona']} · "
        fn = tkfont.Font(root=root, font=fonte("texto", 14))
        lbl(nome, COR_TITULO if lado == "frente" else "#ffb703", fonte("texto", 14), f, lado="left",
            anchor="n")
        lbl(pit["texto"], COR_OURO, fonte("texto", 14), f, max(e(80), W - e(30) - fn.measure(nome)),
            lado="left", anchor="n")
        return ("➜ " if lado == "frente" else "⚠ ") + nome + pit["texto"]

    def desenhar():
        for w in caixa.winfo_children():
            w.destroy()
        caixinhas.clear()
        obs = []
        if dados.erro:
            lbl("Erro no objetivos.json: " + dados.erro, COR_ERRO, fonte("texto", 12), pady=(0, e(6)))
        if est["erro"]:
            lbl(est["erro"], COR_ERRO, fonte("texto", 12), pady=(0, e(6)))
        if est["carregando"]:
            lbl("Lendo o histórico do jogo…", COR_SUB, fonte("texto", 12, "italic"), pady=(0, e(6)))
        if est["aviso"] and time.time() < est["aviso_ate"]:
            lbl(est["aviso"], COR_OURO, fonte("texto", 12), pady=(0, e(6)))

        tk.Frame(caixa, bg=COR_FUNDO, width=W, height=0).pack(anchor="w")
        zona = est["zona"]
        z = dados.zona(zona) if zona else None
        cab = quadro()
        ato = z["ato"] if z else dados.ctx["ato"]
        if logo_img:
            li = tk.Label(cab, image=logo_img, bg=COR_FUNDO, bd=0)
            li.pack(side="left", padx=(0, e(8)))
            ligar(li)
        lbl(romano(ato) if ato else NOME_EXIBIDO, COR_ACENTO_TXT, fonte("titulo", 12), cab,
            lado="left")

        if est["resumo"]:
            lbl(f"Pendências — {romano(ato) if ato else '?'}", COR_TITULO, fonte("titulo", 22))
            obs.append(f"Pendências — {romano(ato) if ato else '?'}")
            algum = False
            permanentes = ("pontos", "buff", "res", "escolha", "desbloqueio")
            for zz in dados.zonas_do_ato(ato) if ato else []:
                pend = [i for i in dados.itens(zz["zona"])
                        if not dados.feito(i["chave"]) and i["tipo"] not in ("dica",)]
                if not pend:
                    continue
                algum = True
                perm = [i for i in pend if i["tipo"] in permanentes]
                drops = len(pend) - len(perm)
                f = quadro(pady=(e(8), 0))
                lbl(zz["zona"], COR_TITULO, fonte("forte", 14), f, lado="left")
                if drops:
                    lbl(f"+{drops} drop{'s' if drops > 1 else ''}", COR_SUB, fonte("texto", 12), f,
                        lado="right", pady=(e(2), 0))
                obs.append(zz["zona"] + (f" (+{drops} drops)" if drops else ""))
                for i in perm:
                    _ic, cor = TIPOS.get(i["tipo"], ("•", COR_TITULO))
                    lbl(f"•  {i['texto']}", cor, fonte("texto", 13))
                    obs.append(f"  • {i['texto']}")
            if not algum:
                lbl("Tudo feito neste ato!", COR_OURO, fonte("forte", 15), pady=(e(10), 0))
        elif not zona:
            lbl("Entre com um personagem", COR_TITULO, fonte("titulo", 20), pady=(e(4), 0))
            lbl("Assim que você carregar uma zona da campanha, aparecem aqui o objetivo, "
                "as recompensas garantidas e o próximo passo. O que você conquistar é marcado sozinho.",
                COR_TEXTO, fonte("texto", 13), pady=(e(4), 0))
            a = cfg["atalhos"]
            for tecla, txt in ((a["mostrar_ocultar"], "mostrar / esconder"),
                               (a["modo_mover"], "mover o overlay"),
                               (a["nota"], "anotar algo na zona"),
                               (a["resumo_ato"], "pendências do ato")):
                f = quadro(pady=(e(4), 0))
                lbl(tecla.upper(), COR_OURO, fonte("forte", 12), f, lado="left")
                lbl(txt, COR_SUB, fonte("texto", 12), f, lado="left", padx=(e(8), 0))
            lbl("Mais opções no ícone da sandália, na bandeja perto do relógio.", COR_SUB,
                fonte("texto", 11, "italic"), pady=(e(8), 0))
        else:
            titulo = z["zona"] if z else zona
            lbl(titulo, COR_TITULO, fonte("titulo", 24))
            obs.append(f"{romano(z['ato'])} · {titulo}" if z else titulo)
            if z and z.get("objetivo"):
                objetivo(z)
                obs.append("Objetivo: " + re.sub(r"[{}]", "", z["objetivo"]))
            if z and z.get("cidade"):
                prox = dados.destino(z)
                if prox:
                    objetivo(z, f"Ir para {{{prox['zona']}}}", prox.get("objetivo") or None)
                    obs.append("Ir para: " + prox["zona"])
                else:
                    objetivo(z, "Rota do ato concluída: siga para o próximo ato")
            itens = dados.itens(zona)
            lista = quadro(pady=(e(8), 0))
            if not z:
                lbl("Zona sem dados (nova?) — F4 para anotar o que tem aqui.", COR_OURO,
                    fonte("texto", 13), lista)
            elif not itens and not z.get("cidade"):
                lbl("Sem recompensas garantidas nesta zona.", COR_SUB,
                    fonte("texto", 13, "italic"), lista)
            for it in itens:
                t = linha_item(it)
                obs.append(t + (f" — {it['como']}" if it.get("como") else ""))
            t = proximo_passo(zona, z)
            if t:
                obs.append(t)

        if est["mover"]:
            tk.Frame(caixa, bg=COR_BORDA, height=1).pack(fill="x", pady=(e(12), e(6)))
            a = cfg["atalhos"]
            lbl("Modo mover — arraste para posicionar · botão direito: menu", COR_OURO,
                fonte("texto", 11))
            lbl(f"{a['mostrar_ocultar'].upper()} ocultar · {a['modo_mover'].upper()} travar · "
                f"{a['nota'].upper()} nota · {a['resumo_ato'].upper()} resumo", COR_SUB, fonte("texto", 11))
            v = dados.obj.get("versao_dados")
            lbl(f"Programa {VERSAO}" + (f" · Dados: {v}" if v else ""), COR_SUB, fonte("texto", 11))
        try:
            with open(D("obs_objetivos.txt"), "w", encoding="utf-8") as f:
                f.write("\n".join(obs))
        except OSError:
            pass

    def avisar(msg, seg=8):
        est["aviso"], est["aviso_ate"] = msg, time.time() + seg
        root.after(int(seg * 1000) + 200, desenhar)

    # ---- ações
    def alternar_mover():
        est["mover"] = not est["mover"]
        est["atravessa"] = None
        aplicar_estilo(not est["mover"])
        faixa.configure(bg=COR_OURO if est["mover"] else COR_ACENTO)
        desenhar()

    def nota():
        if not est["zona"]:
            return
        definir_alpha(cfg["opacidade"])
        texto = simpledialog.askstring("Nova nota", f"Nota para {est['zona']}:", parent=root)
        if texto and texto.strip():
            dados.add_nota(est["zona"], texto.strip())
        desenhar()

    def apagar_nota(texto):
        if messagebox.askyesno("Apagar nota", f"Apagar a nota?\n\n{texto}"):
            dados.remover_nota(est["zona"], texto)
            desenhar()

    def zerar():
        quem = dados.atual or "personagem atual"
        if messagebox.askyesno("Resetar progresso",
                               f"Zerar todo o progresso de {quem}?\n\n"
                               "Bônus recebidos daqui pra frente continuam sendo marcados sozinhos."):
            dados.resetar()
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
        m.add_command(label="Resetar progresso do personagem atual", command=zerar)
        m.add_command(label="Reportar erro / dar sugestão", command=reportar)
        m.add_separator()
        m.add_command(label="Travar posição (sair do modo mover)", command=alternar_mover)
        m.add_command(label="Fechar overlay", command=sair)
        m.tk_popup(e.x_root, e.y_root)

    def reportar():
        import urllib.parse
        import webbrowser
        z = dados.zona(est["zona"]) if est["zona"] else None
        classe = dados.classe.get(dados.atual, "?") if dados.atual else "?"
        corpo = (f"**Versão:** {VERSAO}\n"
                 f"**Zona:** {est['zona'] or '-'} ({z['ato'] if z else 'sem dados'})"
                 f" · código {est['area_id'] or '-'} · nível {est['nivel_area'] or '-'}\n"
                 f"**Classe:** {classe}\n\n"
                 "**Tipo:** erro / sugestão (apague o que não for)\n\n"
                 "**Descreva aqui:**\n\n")
        url = (f"https://github.com/{REPO}/issues/new?"
               + urllib.parse.urlencode({"title": f"[{est['zona'] or 'Geral'}] ", "body": corpo}))
        webbrowser.open(url)

    def em_thread(fn):
        threading.Thread(target=fn, daemon=True).start()

    def acao(nome, *args):
        if nome == "mostrar_ocultar":
            est["visivel"] = not est["visivel"]
        elif nome == "modo_mover":
            alternar_mover()
        elif nome == "nota":
            nota()
        elif nome == "resumo_ato":
            est["resumo"] = not est["resumo"]
            desenhar()
        elif nome == "atualizar_dados":
            em_thread(lambda: atualizar_dados(fila, silencioso=False))
        elif nome == "atualizar_programa":
            em_thread(lambda: atualizar_programa(fila, silencioso=False))
        elif nome == "abrir_pasta" and IS_WIN:
            os.startfile(DADOS_DIR)
        elif nome == "zerar":
            zerar()
        elif nome == "reportar":
            reportar()
        elif nome == "escolher_char":
            dados.definir_atual(args[0])
            desenhar()
        elif nome == "tamanho":
            cfg["escala"] = args[0]
            salvar_config(cfg)
            reabrir(EXE_ATUAL[0] if CONGELADO else None)
            sair()
        elif nome == "autostart":
            iniciar_com_windows(not iniciar_com_windows())
            if bandeja:
                bandeja.update_menu()
        elif nome == "sair":
            sair()

    if keyboard is not None:
        for nome, tecla in cfg["atalhos"].items():
            try:
                keyboard.add_hotkey(tecla, lambda n=nome: fila.put(("tecla", n)))
            except Exception:
                pass

    # ---- eventos
    def tratar(ev, ao_vivo=True):
        """Atualiza o estado da tela. Retorna True se precisa redesenhar."""
        tipo = ev[0]
        if tipo == "sessao":
            est["nivel_char"] = None
        elif tipo == "area":
            est["area_id"], est["nivel_area"] = ev[1], ev[2]
        elif tipo == "nivel":
            est["nivel_char"] = ev[2]
        if tipo == "recompensa" and ao_vivo:
            ult_txt, ult_t = est["ult_recompensa"]
            est["ult_recompensa"] = (ev[1], time.time())
            if ev[1] == ult_txt and time.time() - ult_t < 3:
                return False
        r = dados.evento(ev)
        if tipo == "zona":
            est["zona"], est["resumo"] = dados.ctx["zona"], False   # nome já resolvido pelo código
            if ao_vivo and (est["area_id"] or "")[:1] in ("G", "P"):  # só zonas de campanha
                dados.registrar_nova(est["zona"], est["area_id"], est["nivel_area"])
        if ao_vivo and r:
            if r[0] == "auto":
                avisar(f"✔ Concluído: {r[1][1]['texto']} ({r[1][0]['zona']})", 10)
        return tipo in ("zona", "nivel", "recompensa", "personagem", "sessao")

    def processar_fila():
        mudou = False
        try:
            while True:
                ev = fila.get_nowait()
                tipo = ev[0]
                if tipo == "historico":
                    for e in ev[1]:
                        tratar(e, ao_vivo=False)
                    dados.fim_historico()
                    est["carregando"] = False
                    mudou = True
                elif tipo in ("sessao", "area", "zona", "nivel", "personagem", "recompensa"):
                    mudou |= tratar(ev)
                elif tipo == "erro":
                    est["erro"] = ev[1]
                    mudou = True
                elif tipo == "aviso":
                    avisar(ev[1])
                    mudou = True
                elif tipo == "icones":
                    mudou = True
                elif tipo == "dados_novos":
                    dados.recarregar()
                    mudou = True
                elif tipo == "reiniciar":
                    reabrir(ev[1])
                    sair()
                    return
                elif tipo == "atalho":
                    acao(*ev[1:])
                elif tipo == "tecla":
                    # F2–F5 só agem com o jogo em foco: no navegador o F5 continua sendo "recarregar"
                    if est["mover"] or foco_no_jogo_ou_aqui():
                        acao(ev[1])
        except queue.Empty:
            pass
        if mudou:
            desenhar()
        root.after(100, processar_fila)

    contador = {"n": 0}

    def mouse_sobre_caixinha():
        x, y = root.winfo_pointerxy()
        for w in caixinhas:
            try:
                wx, wy = w.winfo_rootx(), w.winfo_rooty()
                if wx - 3 <= x <= wx + w.winfo_width() + 3 and wy - 3 <= y <= wy + w.winfo_height() + 3:
                    return True
            except tk.TclError:
                pass
        return False

    def laco_mouse():
        """Só as caixinhas ☐ recebem clique; o resto do overlay deixa o clique passar."""
        if not est["mover"]:
            aplicar_estilo(not (est["alpha"] and mouse_sobre_caixinha()))
        root.after(40, laco_mouse)

    def laco_visibilidade():
        quer = est["visivel"] and (cfg["sempre_visivel"] or est["mover"] or foco_no_jogo_ou_aqui())
        alpha = cfg["opacidade"] if quer else 0.0
        if alpha != est["alpha"]:
            definir_alpha(alpha)
            est["alpha"] = alpha
        contador["n"] += 1
        if quer and contador["n"] % 8 == 0:
            manter_no_topo()
        root.after(250, laco_visibilidade)

    def fora_da_barra():
        """Janela de ferramenta: sem botão na barra de tarefas e fora do Alt+Tab."""
        if not IS_WIN:
            return
        h = hwnd()
        estilo = (user32.GetWindowLongW(h, GWL_EXSTYLE) | TOOLWIN) & ~APPWIN
        user32.SetWindowLongW(h, GWL_EXSTYLE, estilo)
        user32.ShowWindow(h, 0)        # SW_HIDE: o Windows só relê o estilo ao reexibir
        user32.ShowWindow(h, 8)        # SW_SHOWNA: mostra sem roubar o foco do jogo

    root.update_idletasks()
    aplicar_estilo(True)
    root.after(150, fora_da_barra)
    desenhar()
    processar_fila()
    laco_visibilidade()
    laco_mouse()
    root.protocol("WM_DELETE_WINDOW", sair)
    if bandeja and "--apos-atualizacao" not in sys.argv:
        def boas_vindas():
            try:
                bandeja.notify("Rodando na bandeja. O overlay aparece quando o Path of Exile 2 "
                               "estiver em primeiro plano.", NOME_EXIBIDO)
            except Exception:
                pass
        root.after(2500, boas_vindas)
    if PREVIEW:
        def foto(nome):
            from PIL import ImageGrab
            root.update()
            x, y = root.winfo_rootx(), root.winfo_rooty()
            ImageGrab.grab((x - 30, y - 30, x + root.winfo_width() + 30, y + root.winfo_height() + 30)
                           ).save(os.path.join(os.environ.get("CAMPAIGNCHECK_SHOTS", "."), nome))
        def tela_toda():
            from PIL import ImageGrab
            ImageGrab.grab().save(os.path.join(os.environ.get("CAMPAIGNCHECK_SHOTS", "."), "0-tela.png"))
            relatorio("inicio")

        def relatorio(quando):
            if IS_WIN:
                ex = user32.GetWindowLongW(hwnd(), GWL_EXSTYLE)
                with open(os.path.join(os.environ.get("CAMPAIGNCHECK_SHOTS", "."), "estilo.txt"), "a") as f:
                    f.write(f"{quando}: toolwindow={bool(ex & TOOLWIN)} appwindow={bool(ex & APPWIN)} "
                            f"clique_atravessa={bool(ex & TRANSP)} nao_rouba_foco={bool(ex & NOACTIVATE)}\n")
        root.after(3000, tela_toda)
        root.after(3200, lambda: acao("mostrar_ocultar"))      # some (transparência 0)
        root.after(3700, lambda: acao("mostrar_ocultar"))      # volta
        root.after(4300, lambda: relatorio("depois de esconder e mostrar"))
        root.after(5000, lambda: foto("1-zona.png"))
        root.after(5500, lambda: acao("modo_mover"))
        root.after(6500, lambda: foto("2-modo-mover.png"))
        root.after(7000, lambda: (acao("modo_mover"), acao("resumo_ato")))
        root.after(8000, lambda: foto("3-resumo.png"))
        root.after(8500, sair)
    root.mainloop()


if __name__ == "__main__":
    rodar()
