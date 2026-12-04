from __future__ import annotations

import numpy as np
import torch
from torch import nn


class RedeLSTM(nn.Module):
    def __init__(self, n_entradas: int, unidades: int):
        super().__init__()
        self.recorrente = nn.LSTM(
            input_size=n_entradas,
            hidden_size=unidades,
            num_layers=1,
            batch_first=True,
        )
        self.saida = nn.Linear(unidades, 1)

    def forward(self, lote: torch.Tensor) -> torch.Tensor:
        estados, _ = self.recorrente(lote)
        return self.saida(estados[:, -1, :]).squeeze(-1)


def montar_sequencia(entradas: np.ndarray, calendario: np.ndarray) -> np.ndarray:
    calendario = np.asarray(calendario, dtype=np.float32)
    repetido = np.repeat(calendario[:, None, :], entradas.shape[1], axis=1)
    return np.concatenate([entradas.astype(np.float32), repetido], axis=-1)


def treinar(
    entradas: np.ndarray,
    calendario: np.ndarray,
    alvos: np.ndarray,
    entradas_validacao: np.ndarray,
    calendario_validacao: np.ndarray,
    alvos_validacao: np.ndarray,
    unidades: int = 32,
    epocas: int = 40,
    paciencia: int = 6,
    semente: int = 42,
) -> tuple[RedeLSTM, dict]:
    torch.manual_seed(semente)
    np.random.seed(semente)
    modelo = RedeLSTM(montar_sequencia(entradas[:1], calendario[:1]).shape[-1], unidades)
    otimizador = torch.optim.Adam(modelo.parameters(), lr=0.001)
    perda = nn.MSELoss()

    def lote(x_np: np.ndarray, c_np: np.ndarray, y_np: np.ndarray):
        x = torch.tensor(montar_sequencia(x_np, c_np))
        y = torch.tensor(np.asarray(y_np, dtype=np.float32))
        return x, y

    x_treino, y_treino = lote(entradas, calendario, alvos)
    x_val, y_val = lote(entradas_validacao, calendario_validacao, alvos_validacao)
    melhor_estado = None
    melhor_rmse = float("inf")
    sem_melhora = 0
    historico = []

    for epoca in range(1, epocas + 1):
        modelo.train()
        otimizador.zero_grad()
        erro = perda(modelo(x_treino), y_treino)
        erro.backward()
        otimizador.step()
        modelo.eval()
        with torch.no_grad():
            previsto = modelo(x_val)
            rmse = torch.sqrt(torch.mean((previsto - y_val) ** 2)).item()
        historico.append({"epoca": epoca, "perda_treino": float(erro.item()), "rmse_validacao": rmse})
        if rmse < melhor_rmse - 1e-4:
            melhor_rmse = rmse
            melhor_estado = {chave: valor.detach().clone() for chave, valor in modelo.state_dict().items()}
            sem_melhora = 0
        else:
            sem_melhora += 1
            if sem_melhora >= paciencia:
                break

    if melhor_estado is None:
        raise RuntimeError("A LSTM não registrou nenhuma época válida.")
    modelo.load_state_dict(melhor_estado)
    modelo.eval()
    return modelo, {"epocas_executadas": historico[-1]["epoca"], "rmse_validacao": melhor_rmse, "historico": historico}


def prever(modelo: RedeLSTM, entradas: np.ndarray, calendario: np.ndarray) -> np.ndarray:
    modelo.eval()
    with torch.no_grad():
        tensor = torch.tensor(montar_sequencia(entradas, calendario))
        return modelo(tensor).numpy()
