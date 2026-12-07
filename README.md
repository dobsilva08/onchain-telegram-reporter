# 🟠 OnChain Telegram Reporter

Sistema automatizado de monitoramento on-chain para criptomoedas com envio de relatórios premium via Telegram.

Projeto desenvolvido em Python utilizando APIs públicas gratuitas, GitHub Actions e automação serverless.

---

# 🚀 Features

✅ Relatórios automáticos via Telegram  
✅ Monitoramento BTC / ETH / SOL  
✅ Dados reais em tempo real  
✅ Pipeline automatizado via GitHub Actions  
⚠️ Whale Activity / Whale Ratio: indisponíveis até integração de fontes on-chain reais  
✅ Fear & Greed Index  
✅ Dominância BTC / ETH  
✅ Dados on-chain BTC  
✅ Histórico persistente  
✅ Score quantitativo automático  
✅ Visual premium estilo institucional  

---

# 📸 Exemplo do Relatório

```text
🟠 RELATÓRIO ON-CHAIN BTC
📅 Diário

📊 Mercado: preço, volume e capitalização
⚠️ Exchange Inflow / Netflow / Reserves: N/D até fonte real
⚠️ Whale Activity / Whale Ratio: N/D até fonte real
⚙️ Contexto da Rede
📊 Interpretação Executiva
```

---

# ⚙️ Stack Utilizada

- Python 3.11
- GitHub Actions
- Telegram Bot API
- CoinGecko API
- mempool.space API
- Alternative.me API

---

# 📂 Estrutura do Projeto

```text
onchain-telegram-reporter/
│
├── .github/
│   └── workflows/
│       └── run-onchain.yml
│
├── collector_unified.py
├── report_unified.py
├── alerts_engine.py
├── telegram_sender.py
├── run_all.py
├── requirements.txt
├── snapshot.json
├── history.json
└── README.md
```

---

# 📊 Métricas Monitoradas

## 📊 Dados de mercado
- Preço, volume 24h, variação 24h/7d, market cap, dominância e ranking via CoinGecko.

## ⚠️ Métricas on-chain ainda não integradas
- Exchange Inflow / Netflow / Reserves: indisponíveis; não inferir a partir de preço ou volume.
- Whale Activity / Whale Ratio / Miner Flow: indisponíveis até integrar dados de endereços e entidades.

## ⚙️ Contexto da Rede
- Hashrate
- Fees
- Fear & Greed

## 📊 Interpretação Executiva
- Score quantitativo
- Viés de mercado
- Classificação de mercado baseada em preço e Fear & Greed (não é score on-chain nem recomendação)

---

# 🔧 Instalação Local

Clone o projeto:

```bash
git clone https://github.com/dobsilva08/onchain-telegram-reporter.git
```

Entre na pasta:

```bash
cd onchain-telegram-reporter
```

Instale dependências:

```bash
pip install -r requirements.txt
```

Execute:

```bash
python run_all.py
```

---

# 🔐 Variáveis de Ambiente

O projeto utiliza:

```text
TELEGRAM_BOT_TOKEN
TELEGRAM_CHAT_ID
KOTE_API_KEY (optional — Kote Charts MVRV/SOPR)
```

Configure no GitHub Secrets:

```text
Settings → Secrets and variables → Actions
```

---

# 🤖 Automação

O sistema roda automaticamente via GitHub Actions utilizando cron schedule.

Exemplo:

```yaml
schedule:
  - cron: "15 9 * * *"
```

---

# 📡 APIs Utilizadas

## CoinGecko
- Preços
- Volume
- Market Cap
- Dominância

https://www.coingecko.com/en/api

---

## mempool.space
- Hashrate
- Fees
- Blocos
- Dados on-chain BTC

https://mempool.space/docs/api/rest

---

## Alternative.me
- Fear & Greed Index

https://alternative.me/crypto/fear-and-greed-index/

---

# 🧠 Roadmap

- [ ] Whale Alerts reais
- [ ] Dashboard Streamlit
- [ ] Gráficos automáticos PNG
- [ ] Relatório semanal
- [ ] Relatório mensal
- [ ] Banco SQLite/PostgreSQL
- [ ] Score multi-fator
- [ ] Alertas inteligentes
- [ ] Funding Rate
- [ ] Open Interest
- [ ] ETF Flows

---

# 📌 Objetivo do Projeto

Construir uma plataforma gratuita e automatizada de inteligência on-chain com foco em:

- automação
- análise quantitativa
- monitoramento institucional
- visual premium
- operação serverless

---

# ⚠️ Disclaimer

Este projeto possui caráter educacional e informativo.

Não constitui recomendação financeira.

---

#  Autor

Douglas Silva

GitHub:
https://github.com/dobsilva08


## Métricas on-chain integradas (BTC)

O coletor consulta Kote Charts para métricas reais de exchanges, baleias, mineradores e valuation:
- Exchange inflow, outflow e netflow (BTC).
- Média móvel de 7 dias do inflow (BTC).
- Reservas de exchanges e variação em 7 dias.
- Transações e volume de transferências ≥100 BTC.
- Depósitos ≥100 BTC destinados a exchanges.
- Exchange Whale Ratio e inflow das 10 maiores entradas.
- Miner inflow, outflow, netflow e reservas.
- MVRV Z-Score, SOPR e média de 7 dias do SOPR.

Os fluxos e a classificação de entidades dependem de carteiras identificadas. Transferências não comprovam compra ou venda, e a cobertura pode ser incompleta ou revista. Os relatórios exibem a data de observação e mantêm N/D quando a coleta falha ou os dados estão fora da janela de atualização.

A API Kote tem limite documentado de 3 requisições por segundo. O coletor serializa as chamadas e valida datas e campos antes de publicar os valores.

**Configuração:** cadastrar `KOTE_API_KEY` em Settings → Secrets and variables → Actions. A chave é necessária para os indicadores Kote. Não colocar a chave no código ou no snapshot.

**Licença dos dados:** uso não comercial com atribuição; uso comercial exige licença prévia da Kote Charts. O relatório inclui atribuição visível a Kote Charts.

### Testes automatizados
O workflow `.github/workflows/onchain-tests.yml` executa compilação Python e testes unitários sem enviar mensagens ao Telegram.

## Novos indicadores (BTC)

- MVRV Z-Score e SOPR diário/média de 7 dias via Kote Charts API. Uso gratuito não comercial com atribuição; requer chave gratuita em KOTE_API_KEY. Sem chave, indicadores aparecem como N/D.
- Oferta agregada de stablecoins e variação aproximada em 30 dias via API pública DeFiLlama, sem chave.
- Fonte Kote Charts: https://kotecharts.com/c/mvrv-z-score e https://kotecharts.com/c/sopr (atribuição no relatório).
- Fonte stablecoins: DeFiLlama https://stablecoins.llama.fi/stablecoincharts/all
- Kote Charts exige atribuição e licença não comercial; uso comercial requer autorização. 
