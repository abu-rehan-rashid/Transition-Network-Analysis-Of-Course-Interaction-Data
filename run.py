"""Local entry point. Bind before opening the temporary run store."""
import argparse
import threading
import webbrowser

from werkzeug.serving import make_server
from app import create_app


def main():
    parser = argparse.ArgumentParser(description="Run Transition Network Analysis locally.")
    parser.add_argument("--no-browser", action="store_true", help="Skip opening the default browser")
    args = parser.parse_args()
    url = "http://127.0.0.1:5055/upload"

    # Starting a second copy must never clear the active copy's run store.
    def dispatch(environ, start_response):
        return site(environ, start_response)

    with make_server("127.0.0.1", 5055, dispatch, threaded=True) as server:
        site = create_app()
        print(f"Transition Network Analysis is running at {url}", flush=True)
        print("Save exports before stopping. Press Ctrl+C to stop.")
        if not args.no_browser:
            threading.Timer(0.5, webbrowser.open, args=(url,)).start()
        server.serve_forever()


if __name__ == "__main__":
    main()
