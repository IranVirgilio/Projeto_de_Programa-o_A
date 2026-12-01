from __future__ import annotations

import json
from abc import ABC
from datetime import datetime
from typing import Any, Optional


# Registro global para permitir a localização rápida de contas por chave Pix
_REGISTRO_CHAVES_PIX: dict[str, ContaCorrente] = {}


def buscar_conta_por_chave_pix(
    chave: str, agencias: Optional[list[Agencia]] = None
) -> Optional[ContaCorrente]:
    """Busca uma ContaCorrente pela chave Pix no registro global ou em uma lista de agências."""
    if chave in _REGISTRO_CHAVES_PIX:
        return _REGISTRO_CHAVES_PIX[chave]

    if agencias:
        for agencia in agencias:
            for cliente in agencia.clientes:
                for conta in cliente.contas:
                    if isinstance(conta, ContaCorrente) and chave in conta.chaves_pix:
                        _REGISTRO_CHAVES_PIX[chave] = conta
                        return conta
    return None


class Transacao:
    def __init__(
        self,
        tipo: str,
        valor: float,
        data: Optional[datetime | str] = None,
    ) -> None:
        self.tipo: str = tipo
        self.valor: float = float(valor)
        if data is None:
            self.data: datetime | str = datetime.now()
        else:
            self.data = data

    def to_dict(self) -> dict[str, Any]:
        if isinstance(self.data, datetime):
            data_formatada = self.data.strftime("%Y-%m-%d %H:%M:%S")
        else:
            data_formatada = str(self.data)

        return {
            "tipo": self.tipo,
            "valor": round(self.valor, 2),
            "data": data_formatada,
        }

    def __str__(self) -> str:
        if isinstance(self.data, datetime):
            data_formatada = self.data.strftime("%Y-%m-%d %H:%M:%S")
        else:
            data_formatada = str(self.data)
        return f"[{data_formatada}] {self.tipo}: R$ {self.valor:.2f}"


class Conta(ABC):
    def __init__(
        self,
        numero: str,
        agencia: Agencia,
        saldo: float = 0.0,
    ) -> None:
        self.numero: str = numero
        self.saldo: float = float(saldo)
        self.agencia: Agencia = agencia
        self.cliente: Optional[Cliente] = None
        self.transacoes: list[Transacao] = []
    def registrar_transacao(
        self,
        tipo: str,
        valor: float,
        data: Optional[datetime | str] = None,
    ) -> Transacao:
        transacao = Transacao(tipo=tipo, valor=valor, data=data)
        self.transacoes.append(transacao)
        return transacao

    def depositar(self, valor: float) -> bool:
        if valor <= 0:
            return False
        self.saldo += valor
        self.registrar_transacao("DEPOSITO", valor)
        return True

    def sacar(self, valor: float) -> bool:
        if valor <= 0 or valor > self.saldo:
            return False
        self.saldo -= valor
        self.registrar_transacao("SAQUE", valor)
        return True

    def transferir(self, valor: float, conta_destino: Conta) -> bool:
        if valor <= 0 or conta_destino is self:
            return False

        limite_disponivel = self.saldo
        if isinstance(self, ContaCorrente):
            limite_disponivel += self.limite_cheque_especial

        if valor > limite_disponivel:
            return False

        self.saldo -= valor
        self.registrar_transacao("TRANSFERENCIA", valor)

        conta_destino.saldo += valor
        conta_destino.registrar_transacao("TRANSFERENCIA", valor)
        return True

    def extrato(self) -> list[Transacao]:
        print(f"=== Extrato da {self.__class__.__name__} {self.numero} ===")
        if not self.transacoes:
            print("Nenhuma transação registrada.")
        else:
            for transacao in self.transacoes:
                print(f"  {transacao}")
        print(f"Saldo atual: R$ {self.saldo:.2f}\n")
        return self.transacoes

    def to_dict(self) -> dict[str, Any]:
        return {
            "tipo": self.__class__.__name__,
            "numero": self.numero,
            "saldo": round(self.saldo, 2),
            "transacoes": [tx.to_dict() for tx in self.transacoes],
        }

    def __str__(self) -> str:
        num_agencia = (
            self.agencia.numero if isinstance(self.agencia, Agencia) else str(self.agencia)
        )
        return (
            f"{self.__class__.__name__} nº {self.numero} | "
            f"Agência: {num_agencia} | Saldo: R$ {self.saldo:.2f}"
        )
    @property
    def tipo(self) -> str:
        return "Corrente" if isinstance(self, ContaCorrente) else "Poupança"


class ContaCorrente(Conta):
    def __init__(
        self,
        numero: str,
        agencia: Agencia,
        saldo: float = 0.0,
        limite_cheque_especial: float = 0.0,
        tarifa_mensal: float = 0.0,
        chaves_pix: Optional[list[str]] = None,
    ) -> None:
        super().__init__(numero=numero, agencia=agencia, saldo=saldo)
        self.limite_cheque_especial: float = float(limite_cheque_especial)
        self.tarifa_mensal: float = float(tarifa_mensal)
        self.chaves_pix: list[str] = []

        if chaves_pix:
            for chave in chaves_pix:
                self.cadastrar_chave_pix(chave)

    def sacar(self, valor: float) -> bool:
        if valor <= 0 or valor > (self.saldo + self.limite_cheque_especial):
            return False
        self.saldo -= valor
        self.registrar_transacao("SAQUE", valor)
        return True

    def cobrar_tarifa(self) -> None:
        self.saldo -= self.tarifa_mensal
        self.registrar_transacao("TARIFA", self.tarifa_mensal)

    def cadastrar_chave_pix(self, chave: str) -> bool:
        if not chave or chave in self.chaves_pix:
            return False
        self.chaves_pix.append(chave)
        _REGISTRO_CHAVES_PIX[chave] = self
        return True

    def enviar_pix(self, valor: float, chave_destino: str) -> bool:
        if valor <= 0 or valor > (self.saldo + self.limite_cheque_especial):
            return False

        conta_destino = buscar_conta_por_chave_pix(chave_destino)
        if conta_destino is None or conta_destino is self:
            return False

        self.saldo -= valor
        self.registrar_transacao("PIX_ENVIADO", valor)
        conta_destino.receber_pix(valor)
        return True

    def receber_pix(self, valor: float) -> bool:
        if valor <= 0:
            return False
        self.saldo += valor
        self.registrar_transacao("PIX_RECEBIDO", valor)
        return True

    def to_dict(self) -> dict[str, Any]:
        dados = super().to_dict()
        dados.update(
            {
                "limiteChequeEspecial": round(self.limite_cheque_especial, 2),
                "tarifaMensal": round(self.tarifa_mensal, 2),
                "chavesPix": list(self.chaves_pix),
            }
        )
        return dados


class ContaPoupanca(Conta):
    def __init__(
        self,
        numero: str,
        agencia: Agencia,
        saldo: float = 0.0,
        taxa_rendimento: float = 0.0,
    ) -> None:
        super().__init__(numero=numero, agencia=agencia, saldo=saldo)
        self.taxa_rendimento: float = float(taxa_rendimento)

    def aplicar_rendimento(self) -> float:
        rendimento = self.saldo * self.taxa_rendimento
        self.saldo += rendimento
        if rendimento > 0:
            self.registrar_transacao("RENDIMENTO", rendimento)
        return rendimento

    def to_dict(self) -> dict[str, Any]:
        dados = super().to_dict()
        dados.update(
            {
                "taxaRendimento": self.taxa_rendimento,
            }
        )
        return dados


class Cliente:
    def __init__(self, nome: str, cpf: str, telefone: str, email: str) -> None:
        self.nome: str = nome
        self.cpf: str = cpf
        self.telefone: str = telefone
        self.email: str = email
        self.contas: list[Conta] = []

    def adicionar_conta(self, conta: Conta) -> None:
        conta.cliente = self
        self.contas.append(conta)

    def remover_conta(self, numero_conta: str) -> bool:
        conta = self.buscar_conta(numero_conta)
        if conta is not None:
            if isinstance(conta, ContaCorrente):
                for chave in conta.chaves_pix:
                    _REGISTRO_CHAVES_PIX.pop(chave, None)
            self.contas.remove(conta)
            return True
        return False

    def buscar_conta(self, numero_conta: str) -> Optional[Conta]:
        for conta in self.contas:
            if conta.numero == numero_conta:
                return conta
        return None

    def saldo_total(self) -> float:
        return sum(conta.saldo for conta in self.contas)

    def to_dict(self) -> dict[str, Any]:
        return {
            "nome": self.nome,
            "cpf": self.cpf,
            "telefone": self.telefone,
            "email": self.email,
            "contas": [conta.to_dict() for conta in self.contas],
        }

    def __str__(self) -> str:
        return (
            f"Cliente: {self.nome} | CPF: {self.cpf} | "
            f"Contas cadastradas: {len(self.contas)}"
        )


class Agencia:
    def __init__(self, numero: str, nome: str, endereco: str) -> None:
        self.numero: str = numero
        self.nome: str = nome
        self.endereco: str = endereco
        self.clientes: list[Cliente] = []

    def adicionar_cliente(self, cliente: Cliente) -> None:
        self.clientes.append(cliente)

    def remover_cliente(self, cpf: str) -> bool:
        cliente = self.buscar_cliente(cpf)
        if cliente is not None:
            self.clientes.remove(cliente)
            return True
        return False

    def buscar_cliente(self, cpf: str) -> Optional[Cliente]:
        for cliente in self.clientes:
            if cliente.cpf == cpf:
                return cliente
        return None

    def listar_clientes(self) -> list[Cliente]:
        print(f"=== Clientes da {self.nome} ({self.numero}) ===")
        for cliente in self.clientes:
            print(f"  {cliente}")
        return self.clientes
    
    def calcular_patrimonio_total(self) -> float:
        return sum(cliente.saldo_total() for cliente in self.clientes)

    def to_dict(self) -> dict[str, Any]:
        return {
            "numero": self.numero,
            "nome": self.nome,
            "endereco": self.endereco,
            "clientes": [cliente.to_dict() for cliente in self.clientes],
        }

    def __str__(self) -> str:
        return f"Agência {self.numero} - {self.nome} ({self.endereco})"


def carregar_dados_json(caminho_arquivo: str) -> list[Agencia]:
    """Lê o arquivo JSON e retorna a lista de objetos Agencia populados."""
    _REGISTRO_CHAVES_PIX.clear()

    with open(caminho_arquivo, mode="r", encoding="utf-8") as arquivo:
        dados = json.load(arquivo)

    agencias: list[Agencia] = []

    for dados_agencia in dados:
        agencia = Agencia(
            numero=dados_agencia["numero"],
            nome=dados_agencia["nome"],
            endereco=dados_agencia["endereco"],
        )

        for dados_cliente in dados_agencia.get("clientes", []):
            cliente = Cliente(
                nome=dados_cliente["nome"],
                cpf=dados_cliente["cpf"],
                telefone=dados_cliente["telefone"],
                email=dados_cliente["email"],
            )

            for dados_conta in dados_cliente.get("contas", []):
                tipo_conta = dados_conta.get("tipo")
                conta: Conta

                if tipo_conta == "ContaCorrente":
                    conta = ContaCorrente(
                        numero=dados_conta["numero"],
                        agencia=agencia,
                        saldo=dados_conta.get("saldo", 0.0),
                        limite_cheque_especial=dados_conta.get("limiteChequeEspecial", 0.0),
                        tarifa_mensal=dados_conta.get("tarifaMensal", 0.0),
                        chaves_pix=dados_conta.get("chavesPix", []),
                    )
                elif tipo_conta == "ContaPoupanca":
                    conta = ContaPoupanca(
                        numero=dados_conta["numero"],
                        agencia=agencia,
                        saldo=dados_conta.get("saldo", 0.0),
                        taxa_rendimento=dados_conta.get("taxaRendimento", 0.0),
                    )
                else:
                    raise ValueError(f"Tipo de conta desconhecido: {tipo_conta}")

                for dados_tx in dados_conta.get("transacoes", []):
                    conta.registrar_transacao(
                        tipo=dados_tx["tipo"],
                        valor=dados_tx["valor"],
                        data=dados_tx.get("data"),
                    )

                cliente.adicionar_conta(conta)

            agencia.adicionar_cliente(cliente)

        agencias.append(agencia)

    return agencias


def salvar_dados_json(caminho_arquivo: str, agencias: list[Agencia]) -> None:
    """Serializa a lista de objetos Agencia e grava no arquivo JSON."""
    dados = [agencia.to_dict() for agencia in agencias]
    with open(caminho_arquivo, mode="w", encoding="utf-8") as arquivo:
        json.dump(dados, arquivo, ensure_ascii=False, indent=2)


# --- Exemplo de validação ---
if __name__ == "__main__":
    ARQUIVO_JSON = "dados_bancarios.json"
    agencias = carregar_dados_json(ARQUIVO_JSON)

    fernanda = agencias[0].buscar_cliente("100.000.016-86")
    if fernanda:
        cc = fernanda.buscar_conta("10020-3")
        if isinstance(cc, ContaCorrente):
            cc.depositar(250.0)
            salvar_dados_json(ARQUIVO_JSON, agencias)
            print("Alterações salvas com sucesso no arquivo JSON.")