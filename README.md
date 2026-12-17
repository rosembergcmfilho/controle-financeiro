# Meu controle financeiro (Telegram + painel web)

Bot de Telegram gratuito para registrar gastos e receitas por mensagem de
texto, com um painel web (gráficos) pra visualizar tudo. Os dados ficam
guardados num banco Postgres gratuito do [Neon](https://neon.tech) — sem
custo nenhum e, diferente do plano free do Render, **sem data de expiração**
e sem risco de apagar tudo a cada novo deploy.

## Como funciona

Você manda uma mensagem pro bot, tipo:

```
50 mercado
gastei 80 reais de luz
recebi 1200 salario
```

O bot identifica o valor, tenta adivinhar a categoria (mercado → Alimentação,
luz → Contas, uber → Transporte, etc.) e grava. Comandos disponíveis:

- `/resumo` — total gasto no mês, por categoria
- `/ultimos` — últimos 10 lançamentos (com o id de cada um)
- `/apagar <id>` — remove um lançamento
- `/ajuda` — instruções

O painel web (outra aba, outro link) mostra os mesmos dados em gráficos:
total do mês, gastos por categoria, histórico dos últimos 6 meses e a lista
de lançamentos recentes.

### Cartões de crédito e faturas

Dá pra organizar os gastos por cartão de crédito, agrupados automaticamente
por fatura (mês de fechamento), igual uma fatura de banco de verdade.

1. Cadastre um cartão uma vez, informando o dia em que a fatura fecha:
   ```
   /novocartao nubank 20
   ```
   (cria o cartão "nubank" com fechamento no dia 20 de cada mês)

2. Pra lançar um gasto nesse cartão, inclua "cartao <nome>" na mensagem:
   ```
   150 mercado cartao nubank
   ```
   O bot calcula sozinho em qual fatura (mês) esse gasto cai, com base na
   data de hoje e no dia de fechamento do cartão. Um gasto feito no dia do
   fechamento ou depois já entra na fatura do mês seguinte.

3. Outros comandos:
   - `/cartoes` — lista os cartões cadastrados
   - `/faturas` — lista as faturas em aberto, com o total de cada uma
   - `/pagar nubank` — marca a fatura em aberto do cartão como paga

Se você marcar uma fatura como paga e depois lançar mais um gasto que
ainda pertence a esse mesmo mês, a fatura é **reaberta automaticamente**
(o total é atualizado) — assim você nunca duplica a fatura do mesmo mês.

O painel web também mostra um cartão resumindo as faturas em aberto de
cada cartão e o histórico das últimas faturas pagas.

Uma mensagem sem "cartao <nome>" continua funcionando exatamente como
antes — vira um gasto "solto", sem vínculo com nenhum cartão.

### Parcelamento

Se a compra no cartão for parcelada, inclua "parcela N/M" na mensagem:

```
114,50 luva boxe cartao nubank parcela 1/2
```

O bot já cria **as duas parcelas de uma vez**, uma na fatura atual e a
outra já na fatura seguinte (mesmo valor cada). Pra uma compra em 12x,
basta mandar "parcela 1/12" — as 12 parcelas são criadas de uma vez,
cada uma na sua fatura correspondente.

### Débitos fixos e receitas recorrentes

Pra coisas que se repetem todo mês (aluguel, internet, salário, etc.),
cadastre um "recorrente" uma única vez:

- `/novofixo aluguel 1000 10` — débito fixo de R$ 1000, todo dia 10
- `/novorecorrente salario 1100 5` — receita recorrente de R$ 1100, todo dia 5
- `/fixos` — lista tudo que está cadastrado

Esses recorrentes **não entram automaticamente** como gasto/receita real.
Em vez disso, o sistema cria uma **pendência** mensal pra cada um — uma
espécie de "a pagar" / "a receber" que fica esperando sua confirmação:

- `/pendentes` — lista o que está aguardando confirmação
- `/confirmar <id>` — confirma que aquele pagamento/recebimento aconteceu
  de verdade, e só aí ele vira um lançamento real (contado nos totais e
  no resumo do mês)

Isso evita que o sistema "finja" que você já recebeu o salário ou já pagou
o aluguel antes de isso realmente acontecer. O painel web também mostra
essas pendências, com o total a pagar e a receber.

**Sobre áudio:** por enquanto o bot só entende texto. Se no futuro você
quiser enviar áudio, dá pra adicionar transcrição (Whisper), mas isso tem
custo por minuto — ver seção "Próximos passos" no fim.

---

## Passo 1 — Criar o bot no Telegram (@BotFather)

1. Abra o Telegram e procure por **@BotFather** (é o bot oficial pra criar
   outros bots).
2. Envie o comando `/newbot`.
3. Escolha um nome de exibição (ex: `Meu Financeiro`).
4. Escolha um *username* que termine em `bot` (ex: `bergfinanceiro_bot`).
5. O BotFather vai te devolver um **token**, algo como:
   ```
   123456789:ABCdefGhIJKlmNoPQRstuVwxYZ
   ```
   Guarde esse token — é a "senha" do seu bot. Você vai usar no passo 3.

---

## Passo 2 — Criar o banco Postgres gratuito no Neon

1. Acesse [neon.tech](https://neon.tech) e crie uma conta gratuita (dá pra
   usar login do GitHub).
2. Crie um novo projeto (ex: `controle-financeiro`). O Neon já cria um
   banco Postgres pronto pra uso.
3. No painel do projeto, procure a **Connection string** (algo como
   `postgresql://usuario:senha@algumhost.neon.tech/nomedobanco?sslmode=require`).
4. Copie essa string inteira — você vai usar no próximo passo como a
   variável `DATABASE_URL`.

Esse banco é gratuito e **não expira**, diferente do Postgres free do
próprio Render (que apaga os dados depois de 30 dias).

---

## Passo 3 — Criar conta gratuita no Render

1. Acesse [render.com](https://render.com) e crie uma conta (dá pra usar
   login do GitHub).
2. Depois de criar a conta, você vai subir este projeto como um **Web
   Service**.

---

## Passo 4 — Subir o projeto

**Opção A — via GitHub (recomendado):**

1. Crie um repositório novo no GitHub e suba esta pasta inteira (todos os
   arquivos `.py`, a pasta `templates/`, `requirements.txt`, etc).
2. No Render, clique em **New +** → **Web Service**.
3. Conecte seu repositório do GitHub.
4. Configure:
   - **Build command**: `pip install -r requirements.txt`
   - **Start command**: `python main.py`
   - **Plan**: Free
5. Em **Environment Variables**, adicione:
   - `TELEGRAM_TOKEN` = (cole o token do passo 1)
   - `DATABASE_URL` = (cole a connection string do Neon, passo 2)
6. Clique em **Create Web Service**.

**Opção B — via arquivo render.yaml (mais automático):**

Este projeto já inclui um `render.yaml`. No Render, use **New +** → **Blueprint**,
aponte pro repositório, e ele já lê as configurações automaticamente — você só
precisa colar o `TELEGRAM_TOKEN` e o `DATABASE_URL` quando pedir.

---

## Passo 5 — Testar

1. Espere o deploy terminar (alguns minutos).
2. Abra o Telegram, procure pelo seu bot (pelo username que você escolheu) e
   mande `/start`.
3. Mande uma mensagem tipo `50 mercado` — o bot deve confirmar o registro.
4. O Render te dá uma URL pública (tipo `https://controle-financeiro.onrender.com`)
   — abra ela no navegador pra ver o painel com os gráficos.

---

## Limitações do plano gratuito do Render

- O serviço "dorme" depois de ~15 minutos sem receber requisições HTTP. Isso
  pode atrasar a primeira resposta do bot depois de um tempo parado (ele
  "acorda" sozinho ao receber a próxima mensagem, mas leva alguns segundos).
- Os dados ficam no Postgres do Neon, não no disco do Render — por isso
  **sobrevivem normalmente a redeploys e reinícios** do serviço web (o
  problema de perda de dados do SQLite no plano free do Render não existe
  mais nesse esquema).

---

## Próximos passos possíveis

- **Áudio**: adicionar transcrição via Whisper (custo baixo, ~R$0,02/min) ou
  um modelo local gratuito (mais lento no plano free).
- **Múltiplos usuários**: hoje os dados são separados por `chat_id` do
  Telegram automaticamente — cada pessoa que conversar com o bot já tem seus
  próprios lançamentos isolados. O painel web, porém, mostra o total de
  todos juntos; dá pra separar por pessoa se for o caso.
- **Virada de mês automática**: hoje `/pendentes` gera a pendência do mês
  atual na hora em que você consulta. Dá pra automatizar isso com um job
  agendado (cron) que roda todo dia 1º e já cria as pendências do mês novo
  sem precisar abrir o bot.

## Rodando localmente (teste, antes de subir no Render)

```bash
pip install -r requirements.txt
export TELEGRAM_TOKEN="seu_token_aqui"
export DATABASE_URL="postgresql://usuario:senha@host/banco?sslmode=require"
python main.py
```

O painel fica em `http://localhost:5000` e o bot já responde no Telegram.
