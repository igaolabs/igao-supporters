# Lista automática de apoiadores (Ultimate QOL)

Gera, sozinha, uma lista **só com nomes** a partir do seu Buy Me a Coffee e a publica num arquivo de texto público.
O mod só vai *ler* esse arquivo; seu token nunca fica no mod nem no repositório (só no "Secret" do GitHub).

**Estado atual:** o mod ainda NÃO baixa nada. A parte do mod está pronta e desligada (`SupportersRemote.Enabled = false`),
à espera da resposta da Thunderstore. Nada disso aparece no painel.

## Quem entra na lista
**Todo mundo** que apoiou e tem nome visível entra, sem precisar concordar com nada.

- Quem quiser escolher o nome que aparece escreve na mensagem do apoio: `ranking: NomeNoJogo`. Sem isso, usa o nome do apoio.
- Apoio anônimo ("Someone") sem nome escolhido não entra (não há nome para mostrar). Apoios reembolsados ou com mensagem oculta ficam de fora. Valores, e-mails e mensagens **nunca** são publicados.
- A ordem das linhas é do maior total para o menor (o valor só serve para ordenar e **nunca** é publicado). Assinaturas contam por período, de forma aproximada.
- Cada linha do arquivo publicado é `Nome|contribuições|primeiro dia|último dia`, por exemplo `Maria|3|2026-01-05|2026-11-20`. Só nome, quantidade de apoios e datas: **nenhum valor**. O mod usa isso para o filtro do card (Mais recentes é o padrão, Maiores apoiadores, Mais contribuições, Mais antigos) e para o selo "2x" de quem apoiou mais de uma vez.
- `manual.txt` aceita a linha simples (`Nome`) ou completa (`Nome|5|2026-01-05|2026-12-01`). Nome sem datas fica no topo em "Maiores apoiadores" e vai para o fim nos filtros por data.
- `manual.txt` = nomes fixos no topo, na ordem escrita. `exclude.txt` = quem pediu para sair (nunca aparece): atenda esses pedidos.
- Quer voltar a exigir permissão? Em `config.json` ponha `"requireOptIn": true`: só entra quem escrever a palavra `ranking`.
- A palavra, o limite de nomes e as taxas de moeda (`"rates"`, ex.: `{"EUR": 1.08}`) também ficam em `config.json`.

## Passo a passo (uma vez só)
1. Crie um repositório **público** no GitHub (ex.: `igao-supporters`) e coloque nele **o conteúdo inteiro desta pasta**, na raiz do repositório: `.github/workflows/update-supporters.yml`, `scripts/update_supporters.py`, `config.json`, `manual.txt`, `exclude.txt`, `docs/supporters.txt`, `tests/mock_test.py` e este `LEIA-ME.md`. (A pasta `.github` é escondida: ao enviar pelo site, arraste a pasta ou use `git`.)
2. **No Buy Me a Coffee:** a opção NÃO está em "Integrações" (Twitter, Discord, Zapier, Webhooks...). Entre com a conta de criador em https://developers.buymeacoffee.com, clique em **"Generate my token"**, dê um nome (ex.: `github-supporters`) e **copie na hora** (ele só aparece uma vez). Não precisa ligar nenhum webhook nem integração.
3. No repositório: Settings > Secrets and variables > Actions > New repository secret. Nome **`BMC_TOKEN`**, valor = o token.
   Em Settings > Actions > General, deixe "Workflow permissions" em **Read and write permissions** (o robô precisa gravar `docs/supporters.txt`).
4. Aba Actions > "Update supporters list" > Run workflow. Ele roda sozinho a cada 6 horas depois disso.
5. O arquivo fica em `docs/supporters.txt`. O endereço para o mod é:
   `https://raw.githubusercontent.com/SEU_USUARIO/SEU_REPO/main/docs/supporters.txt`
   (ou, com GitHub Pages ligado na pasta `docs`: `https://SEU_USUARIO.github.io/SEU_REPO/supporters.txt`).

## Conferir antes de confiar
Os nomes dos campos da API do Buy Me a Coffee foram escritos de acordo com o que se sabe dela, mas confirme com a sua conta:

    set BMC_TOKEN=seu_token        (no Windows; no Linux/Mac: export BMC_TOKEN=...)
    python scripts/update_supporters.py --check-fields    mostra só os NOMES dos campos, sem valores
    python scripts/update_supporters.py --dry-run         mostra a lista que seria publicada, sem gravar

Se um campo tiver outro nome, é só ajustar em `scripts/update_supporters.py` (a função `build`).

## Proteções
- Se a API falhar, ou responder com muito menos gente que antes, o arquivo antigo é mantido (para forçar: `FORCE=1`).
- O GitHub desliga tarefas agendadas depois de 60 dias sem atividade no repositório: se isso acontecer, ligue de novo na aba Actions.
- Teste sem internet e sem token real: `python tests/mock_test.py` (usa uma API falsa).

## Ligar no mod quando a Thunderstore liberar
No arquivo `SupportersRemote.cs` do mod: coloque o endereço do passo 5 em `Url` e troque `Enabled` para `true`.
O mod só aceita `https` e endereços do GitHub (`raw.githubusercontent.com` ou `*.github.io`), não segue redirecionamentos,
limita o tamanho (64 KB) e o tempo (6 s), baixa no máximo a cada 6 horas e guarda a última lista em
`BepInEx/config/UltimateQOL/SupportersCache.txt`. Se falhar, a lista que veio com o mod (`Supporters.txt`) continua valendo.
Avise na descrição da Thunderstore que o mod baixa essa lista pública de nomes (somente leitura, nada é enviado).
