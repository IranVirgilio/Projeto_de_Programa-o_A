from relatorio import Relatorio
import os
from flask import Flask, render_template, request, redirect, url_for, flash
from banco import (
    Agencia,
    Cliente,
    Conta,
    ContaCorrente,
    ContaPoupanca,
    carregar_dados_json,
    salvar_dados_json,
)

app = Flask(__name__)
app.secret_key = "chave_secreta_banco_poo"

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
ARQUIVO_JSON = os.path.join(BASE_DIR, "dados_bancarios.json")

# Carrega o JSON e mantém apenas a primeira agência como agência única do sistema
agencias_carregadas = carregar_dados_json(ARQUIVO_JSON)
agencia_unica: Agencia = (
    agencias_carregadas[0]
    if agencias_carregadas
    else Agencia("0001", "Agência Central", "Centro")
)


# --- Funções auxiliares ---


def buscar_conta_e_titular(numero_conta: str) -> tuple[Conta | None, Cliente | None]:
    for cliente in agencia_unica.clientes:
        conta = cliente.buscar_conta(numero_conta)
        if conta is not None:
            return conta, cliente
    return None, None


def validar_numero_decimal(texto: str) -> bool:
    texto_limpo = texto.strip().replace(",", ".")
    return texto_limpo.replace(".", "", 1).isdigit()


# --- Rotas ---


@app.route("/")
def index():
    return render_template(
        "index.html",
        agencia=agencia_unica,
        clientes=agencia_unica.clientes,
    )


@app.route("/cadastrar_cliente", methods=["GET", "POST"])
def cadastrar_cliente():
    if request.method == "POST":
        nome = request.form.get("nome", "").strip()
        cpf = request.form.get("cpf", "").strip()
        telefone = request.form.get("telefone", "").strip()
        email = request.form.get("email", "").strip()

        if agencia_unica.buscar_cliente(cpf):
            flash("CPF já cadastrado!", "erro")
            return redirect(url_for("cadastrar_cliente"))

        novo_cliente = Cliente(nome=nome, cpf=cpf, telefone=telefone, email=email)
        agencia_unica.adicionar_cliente(novo_cliente)
        salvar_dados_json(ARQUIVO_JSON, [agencia_unica])

        flash(f"Cliente {nome} cadastrado com sucesso!", "sucesso")
        return redirect(url_for("index"))

    return render_template("cadastrar_cliente.html")


@app.route("/cadastrar_conta", methods=["GET", "POST"])
def cadastrar_conta():
    if not agencia_unica.clientes:
        flash("Cadastre um cliente primeiro!", "erro")
        return redirect(url_for("cadastrar_cliente"))

    if request.method == "POST":
        numero = request.form.get("numero", "").strip()
        saldo_texto = request.form.get("saldo", "0").strip()
        tipo = request.form.get("tipo", "").strip()
        cpf_cliente = request.form.get("cpf_cliente", "").strip()

        if not numero:
            flash("Informe o número da conta!", "erro")
            return redirect(url_for("cadastrar_conta"))

        conta_existente, _ = buscar_conta_e_titular(numero)
        if conta_existente:
            flash("Número de conta já existe!", "erro")
            return redirect(url_for("cadastrar_conta"))

        if not validar_numero_decimal(saldo_texto):
            flash("Saldo inicial inválido!", "erro")
            return redirect(url_for("cadastrar_conta"))

        cliente_encontrado = agencia_unica.buscar_cliente(cpf_cliente)
        if not cliente_encontrado:
            flash("Cliente não encontrado!", "erro")
            return redirect(url_for("cadastrar_conta"))

        saldo_float = float(saldo_texto.replace(",", "."))

        if tipo in ("Corrente", "ContaCorrente"):
            limite_texto = request.form.get("limite_cheque_especial", "0").strip() or "0"
            tarifa_texto = request.form.get("tarifa_mensal", "0").strip() or "0"
            nova_conta = ContaCorrente(
                numero=numero,
                agencia=agencia_unica,
                saldo=saldo_float,
                limite_cheque_especial=float(limite_texto.replace(",", ".")),
                tarifa_mensal=float(tarifa_texto.replace(",", ".")),
            )
        else:
            taxa_texto = request.form.get("taxa_rendimento", "0.005").strip() or "0.005"
            nova_conta = ContaPoupanca(
                numero=numero,
                agencia=agencia_unica,
                saldo=saldo_float,
                taxa_rendimento=float(taxa_texto.replace(",", ".")),
            )

        cliente_encontrado.adicionar_conta(nova_conta)
        salvar_dados_json(ARQUIVO_JSON, [agencia_unica])

        flash(f"Conta {numero} criada com sucesso para {cliente_encontrado.nome}!", "sucesso")
        return redirect(url_for("index"))

    return render_template("cadastrar_conta.html", clientes=agencia_unica.clientes)


@app.route("/operacao/<tipo>", methods=["GET", "POST"])
def operacao(tipo):
    if request.method == "POST":
        numero_origem = request.form.get("numero_origem", "").strip()
        valor_texto = request.form.get("valor", "0").strip()

        conta_origem, _ = buscar_conta_e_titular(numero_origem)
        if not conta_origem:
            flash("Conta de origem não encontrada!", "erro")
            return redirect(url_for("operacao", tipo=tipo))

        if tipo not in ("tarifa", "rendimento", "cadastrar_pix") and not validar_numero_decimal(valor_texto):
            flash("Valor inválido!", "erro")
            return redirect(url_for("operacao", tipo=tipo))

        valor = float(valor_texto.replace(",", ".")) if valor_texto else 0.0
        sucesso = False

        if tipo == "depositar":
            sucesso = conta_origem.depositar(valor)
            if sucesso:
                flash(f"Depósito de R$ {valor:.2f} concluído!", "sucesso")

        elif tipo == "sacar":
            sucesso = conta_origem.sacar(valor)
            if sucesso:
                flash(f"Saque de R$ {valor:.2f} concluído!", "sucesso")

        elif tipo == "transferir":
            numero_destino = request.form.get("numero_destino", "").strip()
            conta_destino, _ = buscar_conta_e_titular(numero_destino)
            if not conta_destino:
                flash("Conta de destino não encontrada!", "erro")
                return redirect(url_for("operacao", tipo=tipo))

            sucesso = conta_origem.transferir(valor, conta_destino)
            if sucesso:
                flash("Transferência concluída!", "sucesso")

        elif tipo == "pix":
            chave_destino = request.form.get("chave_destino", "").strip()
            if isinstance(conta_origem, ContaCorrente):
                sucesso = conta_origem.enviar_pix(valor, chave_destino)
                if sucesso:
                    flash(f"Pix de R$ {valor:.2f} enviado para {chave_destino}!", "sucesso")
            else:
                flash("Apenas Conta Corrente pode enviar Pix.", "erro")
                return redirect(url_for("operacao", tipo=tipo))

        elif tipo == "cadastrar_pix":
            nova_chave = request.form.get("nova_chave", "").strip()
            if isinstance(conta_origem, ContaCorrente):
                sucesso = conta_origem.cadastrar_chave_pix(nova_chave)
                if sucesso:
                    flash(f"Chave Pix '{nova_chave}' cadastrada na conta {conta_origem.numero}!", "sucesso")
                else:
                    flash("Chave Pix inválida ou já cadastrada no sistema.", "erro")
                    return redirect(url_for("operacao", tipo=tipo))
            else:
                flash("Apenas Conta Corrente pode cadastrar chave Pix.", "erro")
                return redirect(url_for("operacao", tipo=tipo))

        elif tipo == "tarifa":
            if isinstance(conta_origem, ContaCorrente):
                conta_origem.cobrar_tarifa()
                sucesso = True
                flash(f"Tarifa mensal de R$ {conta_origem.tarifa_mensal:.2f} cobrada!", "sucesso")
            else:
                flash("Apenas Conta Corrente possui tarifa mensal.", "erro")
                return redirect(url_for("operacao", tipo=tipo))

        elif tipo == "rendimento":
            if isinstance(conta_origem, ContaPoupanca):
                rendimento = conta_origem.aplicar_rendimento()
                sucesso = True
                flash(f"Rendimento de R$ {rendimento:.2f} aplicado!", "sucesso")
            else:
                flash("Apenas Conta Poupança possui rendimento.", "erro")
                return redirect(url_for("operacao", tipo=tipo))

        if sucesso:
            salvar_dados_json(ARQUIVO_JSON, [agencia_unica])
            return redirect(url_for("index"))

        flash("Operação falhou. Verifique saldo, limite ou dados informados.", "erro")
        return redirect(url_for("operacao", tipo=tipo))

    return render_template("operacao.html", tipo=tipo)


@app.route("/extrato/<numero>")
def extrato(numero):
    conta, cliente = buscar_conta_e_titular(numero)
    if not conta:
        flash("Conta não encontrada!", "erro")
        return redirect(url_for("index"))

    return render_template(
        "extrato.html",
        conta=conta,
        cliente=cliente,
        historico=conta.transacoes,
    )

@app.route("/relatorios")
def relatorios():
    if not agencia_unica.clientes:
        flash("Nenhum cliente cadastrado para gerar relatórios.", "erro")
        return redirect(url_for("index"))

    cpf_selecionado = request.args.get("cpf", "").strip()
    cliente_selecionado = (
        agencia_unica.buscar_cliente(cpf_selecionado)
        if cpf_selecionado
        else agencia_unica.clientes[0]
    )
    if not cliente_selecionado:
        cliente_selecionado = agencia_unica.clientes[0]

    relatorio = Relatorio(cliente_selecionado)

    fig_pizza = relatorio.grafico_distribuicao_contas()
    fig_barras = relatorio.grafico_movimentacao_mensal()
    fig_linhas = relatorio.grafico_evolucao_temporal()
    analise_ols = relatorio.analise_tendencia_ols()

    grafico_pizza_html = (
        fig_pizza.to_html(full_html=False, include_plotlyjs="cdn")
        if fig_pizza
        else None
    )
    grafico_barras_html = (
        fig_barras.to_html(full_html=False, include_plotlyjs=False)
        if fig_barras
        else None
    )
    grafico_linhas_html = (
        fig_linhas.to_html(full_html=False, include_plotlyjs=False)
        if fig_linhas
        else None
    )
    grafico_tendencia_html = (
        analise_ols["fig"].to_html(full_html=False, include_plotlyjs=False)
        if analise_ols
        else None
    )

    return render_template(
        "relatorios.html",
        clientes=agencia_unica.clientes,
        cliente_selecionado=cliente_selecionado,
        grafico_pizza=grafico_pizza_html,
        grafico_barras=grafico_barras_html,
        grafico_linhas=grafico_linhas_html,
        analise_ols=analise_ols,
        grafico_tendencia=grafico_tendencia_html,
    )
if __name__ == "__main__":
    app.run(debug=True)