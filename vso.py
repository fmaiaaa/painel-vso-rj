from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
import os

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
    counts = {}

    def project(name):
        return counts.setdefault(name, [0] * 5)

    try:
        statuses = ", ".join(f"'{status}'" for status in STATUS)
        query = ("SELECT Empreendimento__r.Name, COUNT(Id) quantidade FROM Produto__c "
                 "WHERE Empreendimento__r.Regional__c='RJ' "
                 "AND Empreendimento__r.UnidadeDeNegocio__c='Direcional' "
                 f"AND StatusUnidade__c IN ({statuses}) GROUP BY Empreendimento__r.Name")
        for row in sf.query_all(query)["records"]:
            project(row["Name"])[0] = row["quantidade"]
        meta = sf.restful(endpoint + "/describe")["reportMetadata"]
        if meta["standardDateFilter"]["column"] != fields[1]:
            raise ValueError("Confira a data de referência do relatório de vendas.")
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
                values = project(name["label"] if name["value"] else "Sem empreendimento")
                for i, window in enumerate(WINDOWS, 1):
                    if 0 <= age < window:
                        values[i] += 1
            start = end + timedelta(days=1)
    finally:
        sf.session.close()
    return pd.DataFrame.from_dict(counts, orient="index", columns=["Estoque"] + [f"Vendas {w}d" for w in WINDOWS]).rename_axis("Empreendimento").sort_index()


def render_vso():
    st.title("VSO por empreendimento")
    day = datetime.now(ZoneInfo("America/Sao_Paulo")).date()
    st.caption(f"Direcional RJ · Períodos encerrados em {day:%d/%m/%Y}, incluindo o dia atual. Estoque atual nos quatro períodos.")
    if st.button("Atualizar vendas e estoque"):
        load_vso.clear()
    data = load_vso(day).copy()
    selected = st.multiselect("Empreendimento", data.index)
    if selected:
        data = data.loc[selected]
    data.loc["Total da seleção"] = data.sum()
    for w in WINDOWS:
        sales = data[f"Vendas {w}d"]
        denominator = sales + data["Estoque"]
        data[f"VSO {w}d"] = 100 * sales / denominator.where(denominator > 0)
    columns = ["Estoque"] + [f"VSO {w}d" for w in WINDOWS] + [f"Vendas {w}d" for w in WINDOWS]
    st.dataframe(data[columns], use_container_width=True, column_config={
        f"VSO {w}d": st.column_config.NumberColumn(format="%.2f%%") for w in WINDOWS})
    st.caption("VSO = vendas por contrato gerado no período ÷ (vendas no período + estoque atual). Estoque inclui " + ", ".join(STATUS) + ". Sem vendas e sem estoque, o VSO fica em branco.")
