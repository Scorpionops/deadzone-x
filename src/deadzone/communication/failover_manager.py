from config.settings import PRIMARY_LINK, SECONDARY_LINK
from src.deadzone.communication.link_simulator import LinkSimulator


class FailoverManager:
    def __init__(self, simulator: LinkSimulator):
        self.simulator = simulator

    def get_active_link(self) -> str | None:
        if self.simulator.is_up(PRIMARY_LINK):
            return PRIMARY_LINK
        if self.simulator.is_up(SECONDARY_LINK):
            return SECONDARY_LINK
        return None

    def transmit(self, payload: str) -> tuple[bool, str]:
        # Try primary first
        if self.simulator.is_up(PRIMARY_LINK):
            if self.simulator.send_packet(PRIMARY_LINK, payload):
                return True, PRIMARY_LINK

        # Auto-failover to secondary if primary fails
        if self.simulator.is_up(SECONDARY_LINK):
            if self.simulator.send_packet(SECONDARY_LINK, payload):
                return True, SECONDARY_LINK

        return False, "NO_LINK_AVAILABLE"