from __future__ import annotations

from typing import Optional
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

from banco import Cliente


class Relatorio:
    """Gera visualizações analíticas a partir dos dados reais de um Cliente."""

    TIPOS_ENTRADA = {"DEPOSITO", "PIX_RECEBIDO", "RENDIMENTO"}
    TIPOS_SAIDA = {"SAQUE", "PIX_ENVIADO", "TARIFA", "TRANSFERENCIA"}

    MESES_PT = {
        1: "Janeiro",
        2: "Fevereiro",
        3: "Março",
        4: "Abril",
        5: "Maio",
        6: "Junho",
        7: "Julho",
        8: "Agosto",
        9: "Setembro",
        10: "Outubro",
        11: "Novembro",
        12: "Dezembro",
    }

    def __init__(self, cliente: Cliente) -> None:
        self.cliente = cliente

    def grafico_distribuicao_contas(self) -> Optional[go.Figure]:
        """1. Gráfico de Pizza (Donut): Distribuição do património entre as contas do cliente."""
        if not self.cliente.contas:
            return None

        dados = [
            {
                "Conta": f"{conta.tipo} ({conta.numero})",
                "Saldo": max(conta.saldo, 0.0),
            }
            for conta in self.cliente.contas
        ]
        df = pd.DataFrame(dados)

        if df["Saldo"].sum() <= 0:
            return None

        fig = px.pie(
            df,
            values="Saldo",
            names="Conta",
            title=f"Distribuição de Patrimônio - {self.cliente.nome}",
            color_discrete_sequence=["#4CAF50", "#2196F3", "#FF9800", "#9C27B0"],
            hole=0.3,
        )
        return fig

    def grafico_movimentacao_mensal(self) -> Optional[go.Figure]:
        """2. Gráfico de Barras: Comparação mensal de entradas e saídas."""
        registos = []

        for conta in self.cliente.contas:
            for tx in conta.transacoes:
                data_dt = pd.to_datetime(tx.data, errors="coerce")
                if pd.isna(data_dt):
                    continue

                if tx.tipo in self.TIPOS_ENTRADA:
                    categoria = "Entradas (Depósitos/Pix)"
                elif tx.tipo in self.TIPOS_SAIDA:
                    categoria = "Saídas (Saques/Pagamentos)"
                else:
                    continue

                registos.append(
                    {
                        "AnoMes": data_dt.strftime("%Y-%m"),
                        "MesNumero": data_dt.month,
                        "Ano": data_dt.year,
                        "Categoria": categoria,
                        "Valor": float(tx.valor),
                    }
                )

        if not registos:
            return None

        df_bruto = pd.DataFrame(registos).sort_values("AnoMes")
        df_bruto["Mês"] = df_bruto.apply(
            lambda r: f"{self.MESES_PT[r['MesNumero']]}/{r['Ano']}", axis=1
        )

        # Garante que todas as combinações de Mês x Categoria existam
        meses_ordenados = df_bruto[["AnoMes", "Mês"]].drop_duplicates()["Mês"].tolist()
        agrupado = (
            df_bruto.groupby(["Mês", "Categoria"], as_index=False)["Valor"]
            .sum()
            .pivot(index="Mês", columns="Categoria", values="Valor")
            .fillna(0.0)
            .reindex(meses_ordenados)
            .reset_index()
        )

        for col in ["Entradas (Depósitos/Pix)", "Saídas (Saques/Pagamentos)"]:
            if col not in agrupado.columns:
                agrupado[col] = 0.0

        df_long = agrupado.melt(
            id_vars="Mês",
            value_vars=["Entradas (Depósitos/Pix)", "Saídas (Saques/Pagamentos)"],
            var_name="Tipo",
            value_name="Valor (R$)",
        )

        fig = px.bar(
            df_long,
            x="Mês",
            y="Valor (R$)",
            color="Tipo",
            barmode="group",
            title=f"Movimentação Financeira Mensal - {self.cliente.nome}",
            color_discrete_map={
                "Entradas (Depósitos/Pix)": "green",
                "Saídas (Saques/Pagamentos)": "red",
            },
        )
        return fig

    def grafico_evolucao_temporal(self, numero_conta: Optional[str] = None) -> Optional[go.Figure]:
        """3. Gráfico de Linhas: Evolução do saldo acumulado ao longo do tempo."""
        contas_alvo = self.cliente.contas
        if numero_conta:
            conta_especifica = self.cliente.buscar_conta(numero_conta)
            contas_alvo = [conta_especifica] if conta_especifica else []

        if not contas_alvo:
            return None

        movimentos = []
        saldo_final_atual = sum(c.saldo for c in contas_alvo)

        for conta in contas_alvo:
            for tx in conta.transacoes:
                data_dt = pd.to_datetime(tx.data, errors="coerce")
                if pd.isna(data_dt):
                    continue

                if tx.tipo in self.TIPOS_ENTRADA:
                    delta = float(tx.valor)
                elif tx.tipo in self.TIPOS_SAIDA:
                    delta = -float(tx.valor)
                else:
                    delta = 0.0

                movimentos.append({"Data": data_dt, "Movimentação": delta})

        if not movimentos:
            return None

        df = pd.DataFrame(movimentos).sort_values("Data").reset_index(drop=True)
        saldo_inicial = saldo_final_atual - df["Movimentação"].sum()
        df["Saldo Acumulado"] = saldo_inicial + df["Movimentação"].cumsum()

        titulo = f"Evolução do Saldo ao Longo do Tempo - {self.cliente.nome}"
        if numero_conta:
            titulo += f" (Conta {numero_conta})"

        fig = px.line(
            df,
            x="Data",
            y="Saldo Acumulado",
            markers=True,
            title=titulo,
            color_discrete_sequence=["purple"],
        )
        fig.update_layout(xaxis_title="Período", yaxis_title="Saldo (R$)")
        return fig