import importlib
import inspect
import pkgutil

PROVIDERS = list()

for importer, modname, ispkg in pkgutil.iter_modules(__path__):
    if modname.startswith("_") or modname == "base":
        continue
    module = importlib.import_module(f".{modname}", __package__)
    for name, cls in inspect.getmembers(module, inspect.isclass):
        if name.endswith("Provider"):
            try:
                instance = cls()
                if hasattr(instance, "company") and callable(getattr(instance, "scrape", None)):
                    PROVIDERS.append(instance)
            except Exception:
                pass
