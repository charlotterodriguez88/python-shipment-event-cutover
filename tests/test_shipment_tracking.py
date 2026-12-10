from shipment_tracking import CampaignService, Shipment, ShipmentUpdate


def test_exception_keeps_pod_and_requires_attention() -> None:
    update = ShipmentUpdate(shipment_id="SHP-1042", recipient="ops@example.com", status="exception", occurred_at="2026-10-24T09:30:00Z", proof_of_delivery_file="pod/SHP-1042.jpg", exception_code="ADDRESS_CHECK")
    service = CampaignService(object(), sender=lambda item, request_id: "msg-42")

    decision = service.record_update(Shipment("SHP-1042"), update)

    assert decision.needs_attention is True
    assert decision.proof_of_delivery_file == "pod/SHP-1042.jpg"
    assert decision.message_id == "msg-42"
