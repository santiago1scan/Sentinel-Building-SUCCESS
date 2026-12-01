"""Node authentication service - Validates the token that identifies a sensor node."""
import logging
from collections.abc import Iterable

from app.core.exceptions import ForbiddenError, UnauthorizedError
from app.core.security import hash_token
from app.models.node import Node
from app.repositories.node_repository import NodeRepository

logger = logging.getLogger(__name__)


class NodeAuthService:
    def __init__(self, node_repo: NodeRepository):
        self.node_repo = node_repo

    async def authenticate(self, token: str) -> Node:
        """Return the active node that owns the token, or raise UnauthorizedError.

        El token nunca se registra en logs: solo el hecho del rechazo.
        """
        node = await self.node_repo.get_by_token_hash(hash_token(token))
        if node is None:
            logger.warning("Rechazo de autenticación de nodo: token desconocido")
            raise UnauthorizedError("Invalid node token")
        if node.revoked_at is not None:
            logger.warning(f"Rechazo de autenticación de nodo {node.code}: credencial revocada")
            raise UnauthorizedError("Node token revoked")
        return node

    @staticmethod
    def ensure_owns_bridges(node: Node, bridge_codes: Iterable[str]) -> None:
        """A node may only report telemetry for itself, never for another bridge."""
        if any(code != node.code for code in bridge_codes):
            raise ForbiddenError("Token does not allow reporting telemetry for this bridge")

    async def ensure_can_report_bridges(
        self, node: Node, bridge_codes: Iterable[str], *, transport: str | None = None
    ) -> None:
        """Allow self-reporting, or same-building neighbor relay when transport == 'lora_relay'."""
        codes = list(bridge_codes)
        foreign_codes = [code for code in codes if code != node.code]
        if not foreign_codes:
            return
        if transport != "lora_relay":
            raise ForbiddenError("Token does not allow reporting telemetry for this bridge")

        relay_building_id = await self.node_repo.get_building_id(node.code)
        if relay_building_id is None:
            raise ForbiddenError("Relay node does not belong to an authorized building")

        for target_code in set(foreign_codes):
            target_building_id = await self.node_repo.get_building_id(target_code)
            if target_building_id is None or target_building_id != relay_building_id:
                logger.warning(
                    f"Rechazo de relay de nodo {node.code} hacia {target_code}: distinto edificio o nodo desconocido"
                )
                raise ForbiddenError("Relay node cannot report telemetry for bridges outside its building")
