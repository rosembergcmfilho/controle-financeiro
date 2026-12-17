# Meu controle financeiro (Telegram + painel web)

Bot de Telegram gratuito para registrar gastos e receitas por mensagem de
texto, com um painel web (gráficos) pra visualizar tudo. Dados ficam
guardados num banco SQLite simples — sem custo nenhum.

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

## Passo 2 — Criar conta gratuita no Render

1. Acesse [render.com](https://render.com) e crie uma conta (dá pra usar
   login do GitHub).
2. Depois de criar a conta, você vai subir este projeto como um **Web
   Service**.

---

## Passo 3 — Subir o projeto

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
6. Clique em **Create Web Service**.

**Opção B — via arquivo render.yaml (mais automático):**

Este projeto já inclui um `render.yaml`. No Render, use **New +** → **Blueprint**,
aponte pro repositório, e ele já lê as configurações automaticamente — você só
precisa colar o `TELEGRAM_TOKEN` quando pedir.

---

## Passo 4 — Testar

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
- O banco SQLite fica no disco do serviço. No plano free, o Render **não
  garante armazenamento persistente entre deploys** — ou seja, se você fizer
  um novo deploy (atualizar o código), o banco pode ser resetado. Pra uso
  pessoal e simples isso costuma ser aceitável, mas se quiser dados
  realmente permanentes, o caminho seria usar um banco externo gratuito
  (ex: um Postgres gratuito no próprio Render, ou no Supabase) no lugar do
  SQLite — posso ajudar a migrar se precisar no futuro.

---

## Próximos passos possíveis

- **Áudio**: adicionar transcrição via Whisper (custo baixo, ~R$0,02/min) ou
  um modelo local gratuito (mais lento no plano free).
- **Múltiplos usuários**: hoje os dados são separados por `chat_id` do
  Telegram automaticamente — cada pessoa que conversar com o bot já tem seus
  próprios lançamentos isolados. O painel web, porém, mostra o total de
  todos juntos; dá pra separar por pessoa se for o caso.
- **Banco persistente**: migrar de SQLite pra Postgres gratuito, se o reset
  de dados no redeploy incomodar.

## Rodando localmente (teste, antes de subir no Render)

```bash
pip install -r requirements.txt
export TELEGRAM_TOKEN="seu_token_aqui"
python main.py
```

O painel fica em `http://localhost:5000` e o bot já responde no Telegram.
