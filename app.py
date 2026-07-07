"""Application entrypoint."""
from gui.main import MainApp


def main() -> None:
    app = MainApp()
    app.run()


if __name__ == "__main__":
    main()
