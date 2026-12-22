# ADR 0001: Modular monolith, not microservices
Status: accepted. One deployable FastAPI app with strict module boundaries plus queue-fed workers. A small team ships faster
and any module can be extracted later because modules already talk through service functions and events.
