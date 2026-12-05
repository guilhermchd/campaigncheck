<img src="icone.png" width="96" align="right">

# Wanderlust Helper — overlay de campanha para Path of Exile 2

*Ferramenta feita por fãs, sem relação com a Grinding Gear Games.*

Overlay que mostra, por cima do jogo, tudo o que é garantido em cada zona da campanha:
pontos de Weapon Set, buffs permanentes, resistências, Uncut Skill/Support/Spirit Gems,
orbs, anéis e baús especiais.

## Instalar
1. Baixe o `WanderlustHelper.exe` na página de **Releases** (lado direito do repositório).
2. Coloque numa pasta sua (ex.: `Documentos\OverlayPoE2`) e abra.
   - Se o Windows mostrar "O Windows protegeu o computador": **Mais informações → Executar assim mesmo**.
3. O programa fica em segundo plano: ícone das sandálias perto do relógio.
   Clique com o botão direito nele para ver as opções (inclusive **Iniciar com o Windows**).

No jogo use **Tela cheia em janela** (Windowed Fullscreen).

## Atalhos
| Tecla | Ação |
|---|---|
| F2 | mostrar / ocultar |
| F3 | modo mover (arrastar; duplo-clique marca item como feito; botão direito = menu) |
| F4 | adicionar nota na zona atual |
| F5 | resumo do que falta no ato |

Cores: dourado = pontos de Weapon Set · verde = buff · azul-claro = resistência · verde-água = gema · azul = gema de suporte · laranja = item · rosa = escolha · `?` = conferir no jogo

## Objetivo da zona
Abaixo do nome de cada zona aparece o objetivo principal dela na campanha (ex.: Red Vale:
"Ativar os 3 obeliscos de runa e matar The Rust King"), inclusive em zonas sem recompensa
garantida. Fica no campo `objetivo` do `objetivos.json`.

Nomes entre chaves no `objetivo` (`Matar {The Rust King}`) aparecem destacados em dourado.

## Itens opcionais
Itens que não são bônus permanentes e vêm de conteúdo opcional (boss opcional, baú, ritual,
quest secundária) levam `"opcional": true` no `objetivos.json` e aparecem com **(Opcional)**.
A linha **Próxima recompensa** ignora os opcionais.

## Ícones dos itens
Os ícones das gemas, orbs, runas e essências são os oficiais do jogo, **baixados pelo próprio
programa** do servidor de imagens da GGG (o mesmo do site de trade) na primeira abertura e
guardados em `%APPDATA%\WanderlustHelper\icones`. Nenhum ícone é distribuído junto com o
programa ou neste repositório. Sem internet, o overlay usa as bolinhas coloridas.
Para forçar um ícone num item, use o campo `"icone"` com o nome exato do item no trade.

## Rota e cidades
A ordem das zonas de cada ato no `objetivos.json` é a **rota recomendada** (no Ato 2: Bone Pits →
Keth → Valley of the Titans por último, por causa das relíquias e do nível da gema da Kabala;
no Ato 4: Kedge Bay/Journey's End primeiro, Arastas e Ngakanu no fim). Nas cidades o overlay
mostra **Ir para …**: a próxima zona da rota depois da mais avançada que o personagem já visitou.

## Tamanho
Ícone da bandeja → **Tamanho**: Normal (100%), Compacto (85%), Pequeno (75%, padrão) ou Mínimo (65%).

## Próximo passo
Abaixo dos itens da zona aparece o próximo item pendente na ordem da campanha
(`➜ Próximo: Freythorn — +30 Spirit`). Se algo ficou para trás no ato, aparece
`⚠ Ficou pra trás: …`. A ordem é a ordem das zonas no `objetivos.json`.

## Jogo em português
As zonas são reconhecidas pelo **código interno da área** (ex.: `G1_2` = Clearfell), que é
o mesmo em qualquer idioma. Os códigos ficam no campo `ids` do `objetivos.json`; os que
faltam o programa aprende sozinho quando alguém joga em inglês (`ids_aprendidos.json`).

## Reportar erro / sugestão
ícone da bandeja → **Reportar erro / dar sugestão** abre uma issue no GitHub já com versão, zona e classe preenchidas.

## Checklist automático
O jogo registra no `Client.txt` cada bônus permanente recebido (pontos de Weapon Set, Spirit,
vida, mana, resistências, escolhas permanentes). O overlay lê essas mensagens e marca o item
sozinho (aparece `✔ … · auto`). Quem decide qual item marcar é o campo `detectar` no `objetivos.json`.

Drops (gemas, orbs, anéis) **não** aparecem no log: clique na caixinha ☐ do item.
Só as caixinhas recebem clique (sem tirar o foco do jogo); o resto do overlay deixa o clique passar.

## Personagens
- Ao abrir, o programa relê o `Client.txt` inteiro e reconstrói o progresso automático de **cada personagem**.
- O jogo só escreve o nome do personagem quando ele sobe de nível, recebe um bônus ou morre.
  Até isso acontecer na sessão, o overlay continua no último personagem identificado.
  Para trocar na hora: ícone da bandeja → **Personagem** → escolha o nome.
- Ao lado do nome aparece a classe, ou a ascensão quando o personagem já tiver uma.
- ícone da bandeja → **Resetar progresso do personagem atual** zera as marcas dele.

## Atualizações
- **Dados** (`objetivos.json`): o programa baixa deste repositório ao abrir e a cada 10 minutos.
  Basta editar o `objetivos.json` aqui no GitHub.
- **Programa**: ao mudar o número no `VERSAO.txt` (ex.: `v1.0.1`), o GitHub Actions gera o `.exe` e publica uma Release.
  O overlay baixa a versão nova sozinho na próxima vez que abrir.

## Visual (tema Brasa)
Fontes **Marcellus SC** e **Spectral** (Google Fonts, licença OFL em `fonts/OFL-licenca.txt`),
embutidas no `.exe` e carregadas só para o programa, sem instalar no Windows.
O nick aparece inteiro (até 23 letras, o limite do jogo); se nick e classe não couberem
juntos, a classe desce de linha.

Para ver o visual sem jogar: faça push na branch `preview`; o GitHub abre o overlay com
`tools/log_preview.txt` num Windows e salva prints em `preview-shots/`.

## Logo
Na pasta `logo/`: `wanderlust.svg` (vetor de cor única: use `fill`/`currentColor` para
recolorir) e PNGs com fundo transparente em dourado, brasa, branco e preto.

## Arquivos do usuário
Ficam em `%APPDATA%\WanderlustHelper` (menu da bandeja → *Abrir pasta de dados*):
`config.json`, `progresso.json`, `notas.json`, `zonas_novas.json` e `obs_objetivos.txt`.

## OBS
A Captura de Jogo não mostra o overlay. Para o chat ver: fonte **Texto (GDI+)** → *Ler do arquivo* →
`%APPDATA%\WanderlustHelper\obs_objetivos.txt`.
