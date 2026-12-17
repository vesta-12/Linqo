# Local report function

The executable function is packaged in [services/report_generator](../services/report_generator) to share the locked Python build and event validation with the worker. The [handler](../services/report_generator/handler.py) validates and renders canonical CSV. The [adapter](../services/report_generator/main.py) accepts private `POST /invoke` events and conditionally creates the object. [Contract](../api/messages.md) · [live checks](../tests/worker/check_generator.py).

Run `docker compose run --rm --no-deps generator-check` with the integrated stack running. A second copy of the handler here would risk drift.
