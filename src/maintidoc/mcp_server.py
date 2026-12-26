"""Serveur MCP du service de maintenance. L'identité vient de l'en-tête signé, jamais des paramètres du modèle."""
from mcp.server.fastmcp import Context, FastMCP
from mcp.server.fastmcp.exceptions import ToolError

from .approval import read_token
from .config import get_settings
from .maintenance import MaintenanceService, Refused

s = get_settings()
service = MaintenanceService(s, s.maintenance_db)
mcp = FastMCP("maintidoc-maintenance", host=s.mcp_host, port=s.mcp_port, stateless_http=True, json_response=True)


def _user(ctx: Context) -> str | None:
    header = ctx.request_context.request.headers.get("authorization", "")
    data = read_token(s, header.removeprefix("Bearer "), "identite")
    return data["sub"] if data else None


def _run(call, *args):
    try:
        return call(*args)
    except Refused as e:
        raise ToolError(str(e)) from None


@mcp.tool()
def get_equipment_history(equipment_id: str, ctx: Context) -> dict:
    """Dernières interventions enregistrées sur un équipement."""
    return {"items": _run(service.history, _user(ctx), equipment_id)}


@mcp.tool()
def get_open_tickets(equipment_id: str, ctx: Context) -> dict:
    """Tickets encore ouverts sur un équipement."""
    return {"items": _run(service.open_tickets, _user(ctx), equipment_id)}


@mcp.tool()
def create_ticket(equipment_id: str, title: str, description: str, approval_token: str, ctx: Context) -> dict:
    """Crée un ticket. Exige une approbation humaine portant sur ce contenu exact."""
    return _run(service.create_ticket, _user(ctx), equipment_id, title, description, approval_token)


if __name__ == "__main__":
    mcp.run(transport="streamable-http")
