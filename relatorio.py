from __future__ import annotations

from typing import Any, Optional
import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import statsmodels.api as sm

from banco import Cliente


class Relatorio:
    """Gera visualizações analíticas e análise de tendência OLS a partir dos dados de um Cliente."""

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

    def _serie_saldo_acumulado(self, numero_conta: Optional[str] = None) -> Optional[pd.DataFrame]:
        """Constrói a série cronológica de movimentações e saldo acumulado."""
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
        return df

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
        registros = []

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

                registros.append(
                    {
                        "AnoMes": data_dt.strftime("%Y-%m"),
                        "MesNumero": data_dt.month,
                        "Ano": data_dt.year,
                        "Categoria": categoria,
                        "Valor": float(tx.valor),
                    }
                )

        if not registros:
            return None

        df_bruto = pd.DataFrame(registros).sort_values("AnoMes")
        df_bruto["Mês"] = df_bruto.apply(
            lambda r: f"{self.MESES_PT[r['MesNumero']]}/{r['Ano']}", axis=1
        )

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
        df = self._serie_saldo_acumulado(numero_conta=numero_conta)
        if df is None:
            return None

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

    def analise_tendencia_ols(self, numero_conta: Optional[str] = None) -> Optional[dict[str, Any]]:
        """4. Regressão Linear Simples (OLS): Calcula a tendência e gera o gráfico de dispersão."""
        df = self._serie_saldo_acumulado(numero_conta=numero_conta)
        if df is None or len(df) < 2:
            return None

        dias_decorridos = (df["Data"] - df["Data"].min()).dt.total_seconds() / 86400.0
        if dias_decorridos.nunique() >= 2:
            eixo_x = np.round(dias_decorridos.to_numpy(dtype=float), 2)
            rotulo_x = "Dias Decorridos desde a 1ª Transação"
            unidade_ritmo = "por dia"
        else:
            eixo_x = np.arange(1, len(df) + 1, dtype=float)
            rotulo_x = "Sequência de Transações"
            unidade_ritmo = "por transação"

        saldos = df["Saldo Acumulado"].to_numpy(dtype=float)

        # Ajuste do modelo OLS com statsmodels
        X = sm.add_constant(eixo_x)
        modelo = sm.OLS(saldos, X)
        resultado = modelo.fit()

        intercepto = float(resultado.params[0])
        coef_angular = float(resultado.params[1])
        r_quadrado = float(resultado.rsquared) if not np.isnan(resultado.rsquared) else 0.0

        if coef_angular > 0:
            classificacao = "Tendência Positiva (Acúmulo de Riqueza)"
            descricao = (
                f"O coeficiente angular é positivo (+R$ {coef_angular:.2f} {unidade_ritmo}), "
                "indicando crescimento patrimonial ao longo do período analisado."
            )
            cor_linha = "green"
        elif coef_angular < 0:
            classificacao = "Tendência Negativa (Redução de Saldo)"
            descricao = (
                f"O coeficiente angular é negativo (-R$ {abs(coef_angular):.2f} {unidade_ritmo}), "
                "indicando que as saídas superam as entradas no período analisado."
            )
            cor_linha = "red"
        else:
            classificacao = "Estabilidade Financeira"
            descricao = "O coeficiente angular é nulo (R$ 0,00), indicando saldo estável no período."
            cor_linha = "blue"

        df_tendencia = pd.DataFrame({"Dias": eixo_x, "Saldo": saldos})

        fig = px.scatter(
            df_tendencia,
            x="Dias",
            y="Saldo",
            trendline="ols",
            title=f"Análise de Tendência de Saldo (Regressão Linear OLS) - {self.cliente.nome}",
            labels={"Dias": rotulo_x, "Saldo": "Saldo em Conta (R$)"},
            trendline_color_override=cor_linha,
        )

        return {
            "fig": fig,
            "coeficiente_angular": coef_angular,
            "intercepto": intercepto,
            "r_quadrado": r_quadrado,
            "classificacao": classificacao,
            "descricao": descricao,
            "positivo": coef_angular >= 0,
        }