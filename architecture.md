# Arquitetura híbrida (local + nuvem)

Este projeto simula um cenário comum em empresas com ERP/banco de dados Oracle
hospedado na nuvem (Oracle Cloud Infrastructure) e múltiplos sites on-premises
conectados a ele por circuitos dedicados (ex.: FastConnect) com IPsec como
contingência.

A solução de monitoramento em si também é híbrida: a **coleta** dos dados
acontece dentro da rede local (onde estão o Zabbix e os switches core), e a
**publicação/visualização** acontece na nuvem, para que o dashboard possa ser
acessado de qualquer lugar sem depender de VPN.

```mermaid
flowchart LR
    subgraph ON_PREM["🏢 Ambiente local (on-premises)"]
        S1[Matriz]
        S2[Filial-A]
        S3[Filial-B]
        ZBX[(Zabbix Server)]
        COL["coleta_onprem.py<br/>(API Zabbix + SSH traceroute)"]
        S1 --> ZBX
        S2 --> ZBX
        S3 --> ZBX
        ZBX --> COL
        S1 -.-> COL
        S2 -.-> COL
        S3 -.-> COL
    end

    subgraph CLOUD["☁️ Nuvem (Object Storage + Dashboard)"]
        PUB["publica_nuvem.py"]
        BUCKET[("Bucket / Object Storage")]
        DASH["Dashboard (index.html)"]
        BUCKET --> DASH
    end

    ORACLE[("Oracle Cloud - ERP")]

    S1 -->|"circuito dedicado / IPsec backup"| ORACLE
    S2 -->|"circuito dedicado / IPsec backup"| ORACLE
    S3 -->|"circuito dedicado / IPsec backup"| ORACLE

    COL -->|"dados.json"| PUB
    PUB -->|"upload"| BUCKET
    DASH -->|"fetch dados.json a cada 9s"| BUCKET
```

## Por que essa divisão

- **Coleta on-prem** (`scripts/coleta_onprem.py`): só a rede local tem
  visibilidade direta ao Zabbix e aos switches core para rodar
  `traceroute`/SSH. Faz sentido rodar essa etapa dentro do perímetro local
  (via `cron`/tarefa agendada).
- **Publicação na nuvem** (`scripts/publica_nuvem.py`): pega o `dados.json`
  gerado localmente e sobe para um destino na nuvem (bucket compatível com
  S3, Oracle Cloud Object Storage, etc.), que também hospeda o dashboard
  estático. Isso mantém o dashboard acessível de fora da rede local sem abrir
  VPN, e sem expor o Zabbix diretamente à internet.
- **Dashboard** (`dashboard/index.html`): 100% estático (HTML/CSS/JS puro),
  atualiza sozinho a cada 9 segundos buscando o `dados.json` mais recente.
  Pode ser hospedado em qualquer lugar com HTTP simples.

## Sobre os dados deste repositório

Todos os nomes de site, operadoras, domínios e endereços IP usados no código
e em `dashboard/dados.json` são fictícios. Os IPs "públicos" usam as faixas
reservadas para documentação (RFC 5737 — `203.0.113.0/24` e
`198.51.100.0/24`); os IPs internos usam faixas privadas (RFC 1918)
diferentes das usadas em qualquer ambiente real.
