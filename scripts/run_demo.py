import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from shipment_tracking import CampaignService, InfraiEmailClient, Shipment, demo_update


def main() -> None:
    update = demo_update()
    client = InfraiEmailClient(api_key=os.environ.get("INFRAI_API_KEY", "local-demo-key"))
    if os.environ.get("INFRAI_LIVE") == "1":
        service = CampaignService(client)
    else:
        service = CampaignService(client, sender=lambda item, request_id: "local-message-1")
    decision = service.record_update(Shipment(update.shipment_id), update)
    print(decision.model_dump_json(indent=2))


if __name__ == "__main__":
    main()
