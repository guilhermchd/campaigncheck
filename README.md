<img src="icone.png" width="96" align="right">

# Wanderlust Helper

**Overlay de campanha para Path of Exile 2.** Mostra, por cima do jogo, o objetivo de cada zona,
tudo o que ela dá de garantido (pontos de Weapon Set, bônus permanentes, gemas, itens) e qual é a
próxima recompensa da rota. O que você conquista é marcado sozinho.

Cobre a campanha inteira da versão 1.0: Atos 1 a 6.

*Ferramenta gratuita feita por fãs, sem relação com a Grinding Gear Games.*

<p align="center"><img src="docs/exemplo.png"></p>

## ⬇️ Baixar

**[Baixar o WanderlustHelper.exe](https://github.com/guilhermchd/campaigncheck/releases/latest/download/WanderlustHelper.exe)** (Windows 10/11)

Não precisa instalar nada. Coloque o arquivo numa pasta sua (ex.: `Documentos\Wanderlust`) e abra.

> **O Windows vai avisar "O Windows protegeu o computador".** Isso acontece com qualquer programa
> novo sem assinatura paga. Clique em **Mais informações → Executar assim mesmo**. O código está
> todo aqui no GitHub, e o `.exe` é gerado automaticamente a partir dele (veja a aba *Actions*).

## Como usar

1. Abra o programa. Ele fica em segundo plano, com o ícone da sandália perto do relógio
   (talvez escondido na setinha **^**).
2. Abra o Path of Exile 2 em **Tela cheia em janela** (*Windowed Fullscreen*).
   No modo tela cheia exclusiva o overlay não aparece.
3. Entre com um personagem. O overlay aparece sozinho quando o jogo está em primeiro plano.

O programa encontra o jogo sozinho (Steam ou cliente da GGG). Se não achar, ele pede para você
escolher o arquivo `Client.txt`, que fica na pasta do jogo → `logs`.

### Atalhos

| Tecla | Ação |
|---|---|
| **F2** | mostrar / esconder |
| **F3** | modo mover: arraste para posicionar, botão direito abre o menu, F3 de novo trava |
| **F4** | anotar algo na zona atual |
| **F5** | pendências do ato |

Os atalhos só funcionam com o jogo em primeiro plano. Todas as outras opções ficam no ícone da
bandeja (botão direito): tamanho, personagem, resetar progresso, iniciar com o Windows etc.

### Marcações

- **Bônus permanentes** (pontos de Weapon Set, Spirit, vida, resistências…) são marcados
  **sozinhos**, porque o jogo registra cada um.
- **Drops** (gemas, orbs, anéis) o jogo não registra: clique na bolinha ao lado do item.
  Só as bolinhas recebem clique; o resto do overlay deixa o clique passar para o jogo.
- O progresso é separado por personagem. Jogando em grupo, as recompensas dos outros jogadores não contam para o seu personagem.
- Itens marcados com **(Opcional)** vêm de conteúdo que não é obrigatório para avançar.
- Nas cidades aparece **Ir para…**, com a próxima zona da rota recomendada.

### Jogo em português

Funciona com o jogo em qualquer idioma: as zonas são reconhecidas pelo código interno da área,
que não muda com o idioma.

### Para streamers (OBS)

A *Captura de Jogo* não pega o overlay. Para mostrar para o chat, adicione uma fonte
**Texto (GDI+)** → *Ler do arquivo* → `%APPDATA%\WanderlustHelper\obs_objetivos.txt`.

## É seguro? Dá ban?

O programa **só lê** o arquivo de log que o próprio jogo escreve (`Client.txt`), o mesmo usado
por ferramentas conhecidas da comunidade. Ele não mexe na memória do jogo, não envia teclas e
não automatiza nada. Não coleta nenhum dado seu: a internet é usada apenas para baixar
atualizações deste repositório e os ícones dos itens do site oficial do jogo.

## Atualizações

O programa se atualiza sozinho. A lista de objetivos é baixada a cada 10 minutos, então
correções chegam sem você fazer nada, e versões novas do programa são instaladas na próxima
vez que ele abrir.

## Achou um erro? Tem uma sugestão?

Ícone da bandeja → **Reportar erro / dar sugestão**. Abre uma página aqui no GitHub já com a
versão e a zona preenchidas (precisa de uma conta no GitHub). Você também pode abrir uma
[issue](https://github.com/guilhermchd/campaigncheck/issues) diretamente.

## Desinstalar

Feche pelo ícone da bandeja → **Sair** e apague o `.exe`. Se quiser apagar também o progresso
e as configurações, apague a pasta `%APPDATA%\WanderlustHelper`.

---

Para quem quer editar os dados ou o código: [docs/DESENVOLVIMENTO.md](docs/DESENVOLVIMENTO.md).

Fontes Marcellus SC e Spectral sob a licença OFL (`fonts/OFL-licenca.txt`). Path of Exile e os
ícones dos itens são da Grinding Gear Games; os ícones não são distribuídos com o programa,
ele baixa do servidor oficial.
