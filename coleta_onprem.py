#!/usr/bin/env python3
"""
coleta_onprem.py
-----------------
Parte "local" do pipeline híbrido de monitoramento.

Roda dentro da rede on-premises (ex.: em um servidor Linux/Windows na Matriz)
com visibilidade direta ao Zabbix e aos switches core de cada site. Responsável
por:

  1. Consultar o Zabbix (API JSON-RPC) para pegar o último valor dos itens
     icmpping / icmppingloss / icmppingsec de cada circuito monitorado
     (ponta do site e ponta na Oracle Cloud, além dos enlaces P2P entre sites).
  2. Conectar via SSH em cada core switch e rodar um traceroute até o destino
     na Oracle Cloud, para identificar em tempo real qual caminho o tráfego
     está usando (circuito próprio, IPsec de contingência, ou saindo por outro
     site via enlace P2P).
  3. Montar o JSON no formato consumido pelo dashboard (dashboard/dados.json)
     e gravar localmente.

Este script é ilustrativo/demonstrativo: os hosts, sites e credenciais são
todos fictícios (veja config.example.yaml). Em produção, a etapa seguinte
(publica_nuvem.py) pega esse arquivo e publica no destino hospedado na nuvem.

Dependências: requests, paramiko, pyyaml (ver requirements.txt)
"""
import json
import logging
import os
from datetime import datetime

import paramiko
import requests
import yaml

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger("coleta_onprem")

CONFIG_PATH = os.environ.get("MONITOR_CONFIG", "scripts/config.yaml")


def load_config(path: str) -> dict:
    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


class ZabbixClient:
    """Cliente mínimo para a API JSON-RPC do Zabbix (somente leitura)."""

    def __init__(self, url: str, token: str):
        self.url = url.rstrip("/") + "/api_jsonrpc.php"
        self.token = token
        self._id = 0

    def _call(self, method: str, params: dict):
        self._id += 1
        headers = {"Content-Type": "application/json-rpc"}
        payload = {
            "jsonrpc": "2.0",
            "method": method,
            "params": params,
            "id": self._id,
        }
        # Zabbix >= 6.4 aceita o token no header Authorization.
        headers["Authorization"] = f"Bearer {self.token}"
        resp = requests.post(self.url, json=payload, headers=headers, timeout=10)
        resp.raise_for_status()
        data = resp.json()
        if "error" in data:
            raise RuntimeError(f"Zabbix API error: {data['error']}")
        return data["result"]

    def last_value(self, item_key: str, host: str):
        """Retorna o último valor histórico (icmpping/icmppingloss/icmppingsec)."""
        items = self._call(
            "item.get",
            {
                "host": host,
                "search": {"key_": item_key},
                "output": ["itemid", "lastvalue", "lastclock"],
            },
        )
        if not items:
            return None
        return items[0]


def traceroute_via_ssh(host: str, user: str, key_path: str, target_ip: str, max_hops: int = 6):
    """Conecta via SSH no core switch e roda um traceroute/tracepath até o destino."""
    client = paramiko.SSHClient()
    client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    client.connect(host, username=user, key_filename=key_path, timeout=8)
    try:
        # Ajuste o comando conforme o SO/appliance do switch (Linux, RouterOS, IOS-XE, etc.)
        cmd = f"traceroute -n -m {max_hops} -w 1 {target_ip}"
        _, stdout, _ = client.exec_command(cmd, timeout=15)
        output = stdout.read().decode(errors="ignore")
        return parse_traceroute(output)
    finally:
        client.close()


def parse_traceroute(raw: str):
    """Extrai (ip, rtt_ms) de cada salto a partir da saída bruta do traceroute."""
    hops = []
    for line in raw.splitlines():
        parts = line.split()
        if len(parts) < 2:
            continue
        # formato típico: "1  10.10.126.38  1.234 ms"
        ip_candidate = parts[1]
        if ip_candidate.count(".") == 3:
            rtt = None
            for token in parts:
                if token.replace(".", "", 1).isdigit():
                    rtt = float(token)
                    break
            hops.append({"ip": ip_candidate, "rtt_ms": rtt or 0})
    return hops


def build_route(site_cfg: dict, zbx: ZabbixClient) -> dict:
    core = site_cfg["core"]
    site_end = site_cfg["site_end"]
    oracle_end = site_cfg["oracle_end"]

    core_ping = zbx.last_value("icmppingsec", core["host"])
    site_ping = zbx.last_value("icmppingsec", site_end["host"])
    oracle_ping = zbx.last_value("icmppingsec", oracle_end["host"])
    oracle_loss = zbx.last_value("icmppingloss", oracle_end["host"])

    trace = traceroute_via_ssh(
        core["mgmt_ip"], core["ssh_user"], core["ssh_key"], site_cfg["oracle_target_ip"]
    )

    return {
        "site": site_cfg["name"],
        "carrier": site_cfg["carrier"],
        "core": {
            "name": core["label"],
            "ip": core["ip"],
            "ok": core_ping is not None,
            "latency_ms": float(core_ping["lastvalue"]) * 1000 if core_ping else None,
        },
        "siteEnd": {
            "ip": site_end["ip"],
            "ok": site_ping is not None,
            "latency_ms": float(site_ping["lastvalue"]) * 1000 if site_ping else None,
        },
        "oracleEnd": {
            "ip": oracle_end["ip"],
            "ok": oracle_ping is not None and float(oracle_loss["lastvalue"]) < 100 if oracle_loss else False,
            "latency_ms": float(oracle_ping["lastvalue"]) * 1000 if oracle_ping else None,
            "note": None,
        },
        "trace": trace,
        "hopRules": site_cfg.get("hop_rules", []),
        "ipsec": site_cfg["ipsec"],
    }


def main():
    cfg = load_config(CONFIG_PATH)
    zbx = ZabbixClient(cfg["zabbix"]["url"], os.environ["ZABBIX_TOKEN"])

    routes = [build_route(site, zbx) for site in cfg["sites"]]

    output = {
        "updated_at": datetime.now().strftime("%d/%m/%Y, %H:%M:%S"),
        "trace_captured_at": datetime.now().strftime("%d/%m/%Y, %H:%M:%S (via SSH nos core switches)"),
        "oracle_routes": routes,
        "oracleNode": cfg["oracle_node"],
        "p2p": cfg["p2p"],
        "ipsecTunnels": cfg.get("ipsec_tunnels", {}),
        "internetLinks": cfg.get("internet_links", {}),
    }

    out_path = cfg.get("output_path", "dashboard/dados.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False, indent=2)

    log.info("dados.json atualizado em %s", out_path)


if __name__ == "__main__":
    main()
