"""Install KB adapters at normal Open WebUI module import; no upstream edits."""
import importlib.abc
import importlib.machinery
import sys

from kb_rag_links import install as install_rag

TARGETS = {'open_webui.retrieval.external', 'open_webui.main'}


def install_checked(module):
    try:
        if module.__name__ == 'open_webui.main':
            from kb_webui_files import install
            install(module)
        else:
            install_rag(module)
    except Exception as exc:
        # Bootstrap checks the actual retrieval and file endpoint. Fail closed.
        print(f'[ERROR] KB: adapter {module.__name__} unavailable ({type(exc).__name__})',
              file=sys.stderr, flush=True)


class AdapterLoader(importlib.abc.Loader):
    def __init__(self, loader):
        self.loader = loader

    def create_module(self, spec):
        return self.loader.create_module(spec)

    def exec_module(self, module):
        self.loader.exec_module(module)
        install_checked(module)


class AdapterFinder(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname not in TARGETS:
            return None
        spec = importlib.machinery.PathFinder.find_spec(fullname, path)
        if spec is not None and spec.loader is not None:
            spec.loader = AdapterLoader(spec.loader)
        return spec


sys.meta_path.insert(0, AdapterFinder())
for target in TARGETS:
    if target in sys.modules:
        install_checked(sys.modules[target])
