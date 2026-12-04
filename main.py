from src.treinamento import executar


def main() -> None:
    for item in executar():
        print(f"{item['modelo']}: RMSE={item['rmse']:.3f} mm, MAE={item['mae']:.3f} mm")


if __name__ == "__main__":
    main()
