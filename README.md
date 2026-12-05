# Overlay de Campanha — Path of Exile 2

Overlay que mostra, por cima do jogo, tudo o que é garantido em cada zona da campanha:
pontos de Weapon Set, buffs permanentes, resistências, Uncut Skill/Support/Spirit Gems,
orbs, anéis e baús especiais.

## Instalar
1. Baixe o `OverlayCampanhaPoE2.exe` na página de **Releases** (lado direito do repositório).
2. Coloque numa pasta sua (ex.: `Documentos\OverlayPoE2`) e abra.
   - Se o Windows mostrar "O Windows protegeu o computador": **Mais informações → Executar assim mesmo**.
3. O programa fica em segundo plano: ícone de estrela ★ perto do relógio.
   Clique com o botão direito nele para ver as opções (inclusive **Iniciar com o Windows**).

No jogo use **Tela cheia em janela** (Windowed Fullscreen).

## Atalhos
| Tecla | Ação |
|---|---|
| F2 | mostrar / ocultar |
| F3 | modo mover (arrastar; duplo-clique marca item como feito; botão direito = menu) |
| F4 | adicionar nota na zona atual |
| F5 | resumo do que falta no ato |
| F6 | marcar o próximo item como feito |

Legenda: ★ pontos · ✚ buff · ◆ resistência · ◈ gema · ◇ suporte · ● item · ⇄ escolha · (?) = conferir no jogo

## Atualizações
- **Dados** (`objetivos.json`): o programa baixa deste repositório ao abrir e a cada 10 minutos.
  Basta editar o `objetivos.json` aqui no GitHub.
- **Programa**: ao mudar o número no `VERSAO.txt` (ex.: `v1.0.1`), o GitHub Actions gera o `.exe` e publica uma Release.
  O overlay baixa a versão nova sozinho na próxima vez que abrir.

## Arquivos do usuário
Ficam em `%APPDATA%\OverlayCampanhaPoE2` (menu da bandeja → *Abrir pasta de dados*):
`config.json`, `progresso.json`, `notas.json`, `zonas_novas.json` e `obs_objetivos.txt`.

## OBS
A Captura de Jogo não mostra o overlay. Para o chat ver: fonte **Texto (GDI+)** → *Ler do arquivo* →
`%APPDATA%\OverlayCampanhaPoE2\obs_objetivos.txt`.
