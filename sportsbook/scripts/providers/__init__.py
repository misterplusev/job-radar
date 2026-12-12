import importlib
import inspect
import pkgutil

PROVIDERS = list()

for importer, modname, ispkg in pkgutil.iter_modules(__path__):
    if modname.startswith("_") or modname == "base":
        continue
    module = importlib.import_module(f".{modname}", __package__)
    for name, cls in inspect.getmembers(module, inspect.isclass):
        if name.endswith("Provider") and cls.__module__ == module.__name__:
            instance = cls()
            if not getattr(instance, "company", "") or not callable(getattr(instance, "scrape", None)):
                raise TypeError(f"Invalid provider {module.__name__}.{name}")
            PROVIDERS.append(instance)

if len(PROVIDERS) != 24 or len({p.company for p in PROVIDERS}) != 24:
    raise RuntimeError("Expected exactly 24 distinct sportsbook providers")
