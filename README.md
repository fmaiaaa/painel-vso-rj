# VSO por empreendimento | Direcional RJ

Painel Streamlit de vendas sobre oferta em 30, 60, 90 e 120 dias. Cada janela usa as vendas do relatório de contratos gerados e a quantidade atual de unidades nos quatro status de estoque.

Com Python 3.11 ou superior, instale as dependências com `python -m pip install -r requirements.txt`. Configure uma seção `[salesforce]` com as chaves `USER`, `PASSWORD`, `TOKEN` e `DOMAIN` em `.streamlit/secrets.toml`, ou indique um arquivo TOML existente com a variável `SALESFORCE_SECRETS_FILE`.

Execute `python -m streamlit run painel_vso.py`.
