# Desenvolvimento

## Arquivos

| Arquivo | O que é |
|---|---|
| `overlay.py` | o programa inteiro (Python 3.12 + Tkinter) |
| `objetivos.json` | zonas, objetivos e recompensas. É baixado pelos usuários a cada 10 min |
| `VERSAO.txt` | mudar este número publica uma versão nova do programa |
| `fonts/`, `logo/`, `icone.ico`, `icones_embutidos/` | embutidos no `.exe` |
| `tools/log_preview*.txt` | logs de teste usados na pré-visualização |

## Editar os dados (`objetivos.json`)

Basta editar e fazer commit na `main`: todos os usuários recebem em até 10 minutos, sem versão nova.

Cada zona:

```json
{
 "id": "red-vale",
 "ato": "Ato 1",
 "zona": "The Red Vale",
 "aliases": [],
 "ids": ["G1_5"],
 "objetivo": "Ativar os 3 {Obelisks of Rust}, matar {The Rust King} e levar as runas ao {Renly}",
 "itens": [ ... ]
}
```

Cada item:

```json
{
 "id": "2-pontos-de-weapon-set",
 "tipo": "pontos",
 "texto": "+2 pontos de Weapon Set",
 "como": "Matar The Crowbell (dropa o livro)",
 "detectar": "Weapon Set|Conjunto de Armas",
 "opcional": true,
 "conferir": true,
 "icone": "Nome exato do item no trade"
}
```

- **`id` (zona e item): nunca mude nem reaproveite.** É ele que guarda as marcações dos jogadores.
  O `texto` pode mudar à vontade. Item novo = `id` novo (letras minúsculas, números e hífen).
  Se trocar um `id` por engano, coloque o texto antigo em `"antigos": ["..."]` para as marcações migrarem.
- `tipo`: `pontos`, `buff`, `res`, `gema`, `suporte`, `item`, `desbloqueio`, `escolha`, `dica`.
- `objetivo`: nomes entre chaves (`{The Rust King}`) aparecem destacados.
- `detectar`: expressão regular aplicada às mensagens de bônus recebido no `Client.txt`
  (em inglês e português). Quando bate, o item é marcado sozinho.
- `opcional`: mostra **(Opcional)** e a linha *Próxima recompensa* ignora o item.
- `conferir`: mostra o `?` (informação ainda não confirmada no jogo).
- `ids`: códigos internos da área (ex.: `G1_2`), iguais em qualquer idioma. Os que faltam o
  programa aprende sozinho (`ids_aprendidos.json` na pasta de dados).
- `cidade: true` nas cidades: mostra *Ir para…* com a próxima zona da rota.
- A **ordem das zonas** dentro de cada ato é a rota recomendada.

## Publicar uma versão nova do programa

1. Mude o número no `VERSAO.txt` (ex.: `v1.10.0`) e faça commit na `main`.
2. O GitHub Actions (`release.yml`) gera o `.exe` num Windows e publica a Release.
3. Os programas abertos baixam a versão nova sozinhos na próxima vez que abrirem.

## Ver o visual sem jogar

Faça push na branch `preview`: o `preview.yml` abre o overlay num Windows com os logs de
`tools/` e salva prints em `preview-shots/`.

## Dados do usuário

`%APPDATA%\WanderlustHelper`: `config.json` (só o que o usuário mudou), `progresso.json`,
`notas.json`, `zonas_novas.json` (zonas sem dados que o jogador visitou), `ids_aprendidos.json`,
`icones/` (cache dos ícones oficiais) e `obs_objetivos.txt`.

## Ícones

Gemas, orbs, runas e essências usam os ícones oficiais, baixados em tempo de execução de
`pathofexile.com/api/trade2/data/static` + `web.poecdn.com`. Nenhum ícone do jogo é distribuído
no repositório. O livro de pontos fica em `icones_embutidos/`.

## Logo

`logo/wanderlust.svg` (vetor de uma cor: use `currentColor`) e PNGs transparentes em dourado,
brasa, branco e preto.
