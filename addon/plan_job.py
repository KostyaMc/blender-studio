"""Run local inference in a child Python process so Blender remains responsive."""
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryFile
from time import monotonic

from .provider import MAX_REPLY, validate_plan


def _python_binary():
    version = f"{sys.version_info.major}.{sys.version_info.minor}"
    binary = "python.exe" if sys.platform == "win32" else f"python{version}"
    path = Path(sys.prefix) / "bin" / binary
    if not path.is_file():
        raise ValueError("Встроенный Python Blender не найден")
    return path


class PlanJob:
    def __init__(self, request):
        self.deadline = monotonic() + 135
        package = Path(__file__).resolve().parent
        args = [str(_python_binary()), "-E", "-B", "-m", f"{package.name}.provider"]
        flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
        with TemporaryFile() as input_file:
            input_file.write(json.dumps(request, ensure_ascii=False, allow_nan=False).encode("utf-8"))
            input_file.seek(0)
            self.output = TemporaryFile()
            try:
                self.process = subprocess.Popen(args, cwd=package.parent, stdin=input_file,
                                                stdout=self.output, stderr=subprocess.DEVNULL,
                                                creationflags=flags)
            except OSError:
                self.output.close()
                raise

    def poll(self):
        if self.process.poll() is None:
            if monotonic() >= self.deadline:
                raise ValueError("Истекло время ожидания ответа Ollama")
            return None
        if self.process.returncode:
            raise ValueError("Процесс помощника завершился с ошибкой")
        self.output.seek(0)
        data = self.output.read(MAX_REPLY + 1)
        if len(data) > MAX_REPLY:
            raise ValueError("Ответ помощника превышает допустимый размер")
        result = json.loads(data)
        if "error" in result:
            raise ValueError(result["error"])
        return validate_plan(result["commands"])

    def close(self):
        try:
            if self.process.poll() is None:
                self.process.kill()
                self.process.wait()
        finally:
            self.output.close()
