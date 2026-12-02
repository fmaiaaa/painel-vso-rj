from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
import os
import hashlib
import json
import unicodedata
from pathlib import Path

import pandas as pd
import streamlit as st

WINDOWS = (30, 60, 90, 120)
STATUS = ("Mirror", "Disponível", "Fora de Venda - Comercial", "Fora de venda")


@st.cache_data(ttl=900)
def load_vso(day):
    import tomllib
    from simple_salesforce import Salesforce

    path = os.environ.get("SALESFORCE_SECRETS_FILE")
    if path:
        with open(path, "rb") as source:
            config = tomllib.load(source)["salesforce"]
    else:
        config = st.secrets["salesforce"]
    sf = Salesforce(username=config["USER"], password=config["PASSWORD"],
                    security_token=config["TOKEN"], domain=config.get("DOMAIN", "login"))
    endpoint = "analytics/reports/00O3Z000005ZsPmUAK"
    fields = ["Opportunity.Empreendimento__c.Name", "Opportunity.ContratoGeradoEm__c"]
    channels = json.loads(Path(__file__).with_name("canais.json").read_text())
    stock = {}
    sales = []
    hierarchy = ["Opportunity.Gerente_regional__c", "Opportunity.Gerente_de_vendas__c"]

    sale_flags = ["Opportunity.Termo_de_reserva__c", "Opportunity.Venda_Futura__c"]

    def key(cell):
        name = str(cell.get("value") or "")
        normalized = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
        return hashlib.sha256(" ".join(normalized.upper().split()).encode()).hexdigest()

    try:
        statuses = ", ".join(f"'{status}'" for status in STATUS)
        query = ("SELECT Empreendimento__r.Name, COUNT(Id) quantidade FROM Produto__c "
                 "WHERE Empreendimento__r.Regional__c='RJ' "
                 "AND Empreendimento__r.UnidadeDeNegocio__c='Direcional' "
                 f"AND StatusUnidade__c IN ({statuses}) GROUP BY Empreendimento__r.Name")
        for row in sf.query_all(query)["records"]:
            stock[row["Name"]] = row["quantidade"]
        regions = {}
        for row in sf.query_all("SELECT Name, Regiao__c, CidadeObra__c, Cidade__c FROM Empreendimento__c WHERE Regional__c='RJ' AND UnidadeDeNegocio__c='Direcional'")["records"]:
            city = row["CidadeObra__c"] or row["Cidade__c"]
            region = row["Regiao__c"] or (f"Município · {city.strip().title()}" if city else "Sem região cadastrada")
            regions.setdefault(row["Name"], set()).add(region)
        meta = sf.restful(endpoint + "/describe")["reportMetadata"]
        if meta["standardDateFilter"]["column"] != fields[1]:
            raise ValueError("Confira a data de referência do relatório de vendas.")
        meta["detailColumns"] = list(dict.fromkeys(meta["detailColumns"] + hierarchy + sale_flags))
        start = day - timedelta(days=119)
        while start <= day:
            end = min(start + timedelta(days=29), day)
            dates = dict(meta["standardDateFilter"], durationValue="CUSTOM",
                         startDate=start.isoformat(), endDate=end.isoformat())
            import time
            from simple_salesforce.exceptions import SalesforceRefusedRequest
            payload = {"reportMetadata": dict(meta, standardDateFilter=dates)}
            try:
                report = sf.restful(endpoint + "?includeDetails=true", method="POST", json=payload)
            except SalesforceRefusedRequest as exc:
                if "500" not in str(exc) or "60" not in str(exc):
                    raise
                job = sf.restful(endpoint + "/instances?includeDetails=true", method="POST", json=payload)
                for _ in range(90):
                    report = sf.restful(endpoint + "/instances/" + job["id"])
                    if report.get("attributes", report).get("status") == "Success":
                        break
                    if report.get("attributes", report).get("status") in ("Error", "Aborted"):
                        raise RuntimeError("Falha no relatório assíncrono de vendas.")
                    time.sleep(2)
                else:
                    raise TimeoutError("O Salesforce ainda não concluiu o relatório.")
            fact = report["factMap"]["T!T"]
            rows = fact.get("rows", [])
            if not report.get("allData") or len(rows) != fact["aggregates"][meta["aggregates"].index("RowCount")]["value"]:
                raise ValueError("Relatório de vendas incompleto.")
            for row in rows:
                name, contract_date = [row["dataCells"][meta["detailColumns"].index(f)] for f in fields]
                age = (day - pd.Timestamp(contract_date["value"]).date()).days
                regional, manager = [row["dataCells"][meta["detailColumns"].index(f)] for f in hierarchy]
                channel = "Fora do cadastro selecionado"
                if key(manager) in channels["IMOB"]:
                    channel = "IMOB"
                elif key(regional) in channels["DV RJ"]:
                    channel = "DV RJ"
                flags = []
                for field in sale_flags:
                    raw = row["dataCells"][meta["detailColumns"].index(field)]["value"]
                    flags.append(str(raw).strip().lower() in {"true", "1", "sim"})
                sales.append((name["label"] if name["value"] else "Sem empreendimento", channel, age, *flags))
            start = end + timedelta(days=1)
    finally:
        sf.session.close()
    transactions = pd.DataFrame(sales, columns=["Empreendimento", "Canal", "Idade", "Venda facilitada", "Venda futura"])
    projects = sorted(set(stock) | set(transactions["Empreendimento"]))
    inventory = pd.DataFrame(index=pd.Index(projects, name="Empreendimento"))
    inventory["Estoque"] = [stock.get(name, 0) for name in projects]
    inventory["Região"] = [" / ".join(sorted(regions.get(name, {"Sem região cadastrada"}))) for name in projects]
    return inventory, transactions


def rates(table):
    table = table.copy()
    for w in WINDOWS:
        sales = table[f"Vendas {w}d"]
        denominator = sales + table["Estoque"]
        table[f"VSO {w}d"] = 100 * sales / denominator.where(denominator > 0)
    return table


def render_vso():
    st.markdown("""
    <style>
    .stApp {background:#f5f8fc;color:#17304c}
    .block-container {max-width:1380px;padding-top:3rem}
    h1,h2,h3 {color:#103d73}
    [data-testid="stMetric"] {background:white;border:1px solid #dbe4ef;
      border-top:4px solid #145da6;border-radius:12px;padding:1rem}
    [data-testid="stMetricValue"] {color:#103d73;font-weight:650}
    </style>""", unsafe_allow_html=True)
    st.title("Vendas sobre oferta")
    day = datetime.now(ZoneInfo("America/Sao_Paulo")).date()
    st.caption(f"Direcional · Rio de Janeiro · Contratos gerados até {day:%d/%m/%Y}")
    if st.button("Atualizar vendas e estoque"):
        load_vso.clear()
    inventory, transactions = load_vso(day)
    left, middle, right = st.columns([1, 1, 2])
    channel = left.selectbox("Canal comercial", ["Todos", "DV RJ", "IMOB", "Fora do cadastro selecionado"])
    sale_type = middle.selectbox("Tipo de venda", ["Todas", "Venda facilitada", "Venda futura"])
    selected = right.multiselect("Empreendimento", inventory.index)
    data = inventory.loc[selected].copy() if selected else inventory.copy()
    if channel != "Todos":
        transactions = transactions[transactions["Canal"] == channel]
    if sale_type != "Todas":
        transactions = transactions.loc[transactions[sale_type].eq(True)]
    for w in WINDOWS:
        volumes = transactions.loc[transactions["Idade"].between(0, w - 1), "Empreendimento"].value_counts()
        data[f"Vendas {w}d"] = volumes.reindex(data.index, fill_value=0).astype(int)
    volumes = data.drop(columns="Região")
    total = rates(volumes.sum().to_frame().T).iloc[0]
    st.subheader("VSO geral")
    st.caption("Canal e tipo filtram as vendas. O estoque é compartilhado e considera todos os empreendimentos selecionados.")
    for col, w in zip(st.columns(4), WINDOWS):
        value = total[f"VSO {w}d"]
        col.metric(f"{w} dias", "—" if pd.isna(value) else f"{value:.2f}%".replace(".", ","))
    columns = ["Estoque"] + [f"VSO {w}d" for w in WINDOWS] + [f"Vendas {w}d" for w in WINDOWS]
    for title, table in [("VSO por região", data.groupby("Região").sum(numeric_only=True)),
                         ("VSO por empreendimento", volumes)]:
        st.subheader(title)
        if title == "VSO por região":
            st.caption("Quando o cadastro de região está vazio, o agrupamento usa o município do empreendimento.")
        st.dataframe(rates(table)[columns], width="stretch", column_config={
            f"VSO {w}d": st.column_config.NumberColumn(format="%.2f%%") for w in WINDOWS})
    st.caption("VSO = vendas ÷ (vendas + estoque atual). Status de estoque: " + ", ".join(STATUS) + ".")
