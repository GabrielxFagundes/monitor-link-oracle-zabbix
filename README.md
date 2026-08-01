# MonitorLink Oracle — Dashboard de Conectividade Híbrida (Zabbix + Oracle Cloud)

> ⚠️ **Projeto de portfólio.** Todos os sites, operadoras, domínios, e-mails e
> endereços IP usados aqui são **fictícios**. Nenhum dado real de nenhuma
> empresa foi incluído neste repositório — veja [docs/architecture.md](docs/architecture.md#sobre-os-dados-deste-repositório)
> para os detalhes de como a anonimização foi feita.

Dashboard para acompanhar, em tempo (quase) real, a saúde dos circuitos
dedicados entre sites on-premises e um ambiente Oracle hospedado na nuvem
(cenário típico de ERP/banco de dados Oracle em Oracle Cloud Infrastructure
acessado via FastConnect), com fallback por túnel IPsec quando o circuito
próprio de um site cai.

![Dashboard](docs/screenshot.png)

## Por que "híbrido"

O projeto simula dois níveis de ambiente híbrido ao mesmo tempo:

1. **A infraestrutura monitorada é híbrida**: sites on-premises (Matriz,
   Filial-A, Filial-B) conectados a um ambiente Oracle na nuvem por circuito
   dedicado, com IPsec sobre internet como contingência.
2. **A própria solução de monitoramento é híbrida**: a coleta dos dados
   (Zabbix + SSH traceroute) roda dentro da rede local, enquanto a
   publicação e a visualização (dashboard) ficam hospedadas na nuvem — veja
   o diagrama completo em [docs/architecture.md](docs/architecture.md).

## O que o dashboard mostra

- Para cada site: o caminho completo até a Oracle Cloud (core switch → ponta
  do circuito no site → ponta na Oracle Cloud), latência de cada salto, e um
  veredito automático (circuito próprio saudável, rota alternativa via outro
  site, saída por túnel IPsec, ou rota não identificada).
- A lógica de interpretação (`interpretTrace` em `dashboard/index.html`) casa
  o traceroute mais recente com regras conhecidas de cada site para explicar
  em português simples *por onde* o tráfego está passando agora — não só *se*
  está passando.
- Enlaces ponto a ponto dedicados entre os próprios sites (usados como rota
  de contingência entre eles).

## Stack

- **Coleta**: Python (`requests` para a API do Zabbix, `paramiko` para SSH),
  rodando on-premises.
- **Publicação**: Python (`boto3` para object storage compatível com S3, ou
  HTTP simples), rodando como ponte para a nuvem.
- **Dashboard**: HTML/CSS/JS puro, sem framework e sem build step — um único
  arquivo estático que dá `fetch()` periódico em um `dados.json`.

## Estrutura do repositório

```
.
├── dashboard/
│   ├── index.html        # dashboard estático (HTML/CSS/JS puro)
│   └── dados.json         # dados de exemplo (fictícios) consumidos pelo dashboard
├── scripts/
│   ├── coleta_onprem.py    # coleta on-prem (Zabbix API + SSH traceroute)
│   ├── publica_nuvem.py    # publica o dados.json num destino na nuvem
│   └── config.example.yaml # exemplo de configuração (sites, IPs, etc. fictícios)
├── docs/
│   ├── architecture.md    # diagrama e explicação da arquitetura híbrida
│   └── screenshot.png
├── requirements.txt
└── LICENSE
```

## Rodando localmente

O dashboard é só HTML/CSS/JS estático, então qualquer servidor HTTP simples
serve:

```bash
cd dashboard
python3 -m http.server 8080
# abra http://localhost:8080
```

Para testar o pipeline de coleta/publicação (contra um Zabbix e sites de
verdade, ajustando `scripts/config.example.yaml` para o seu ambiente):

```bash
pip install -r requirements.txt

cp scripts/config.example.yaml scripts/config.yaml   # e ajuste para o seu ambiente
export ZABBIX_TOKEN="..."
python3 scripts/coleta_onprem.py

export PUBLISH_MODE=s3
export CLOUD_BUCKET="..." CLOUD_ACCESS_KEY="..." CLOUD_SECRET_KEY="..."
python3 scripts/publica_nuvem.py
```

## Contexto

Este projeto nasceu de um dashboard que desenvolvi para monitorar, via
Zabbix, a conectividade entre unidades locais e um ambiente Oracle. Esta
versão pública foi recriada com dados e nomes 100% fictícios para servir de
amostra do trabalho, sem expor nenhuma informação real de rede ou de
qualquer organização.

## Licença

[MIT](LICENSE)
