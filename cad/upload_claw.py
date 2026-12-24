#!/usr/bin/env python3
"""Create the private '75019E claw' Onshape document and add the claw model to it.

No keys are stored here: the request must be authenticated from outside
(an environment network secret for cad.onshape.com).
Progress is kept in upload_state.json so a rerun does not create duplicates.
"""
import json
import pathlib
import sys
import urllib.error
import urllib.request

HOST = "https://cad.onshape.com"
NAME = "75019E claw"
HERE = pathlib.Path(__file__).resolve().parent
STATE = HERE / "upload_state.json"


def call(method, path, body=None):
    req = urllib.request.Request(
        HOST + path,
        method=method,
        data=None if body is None else json.dumps(body).encode(),
        headers={"Accept": "application/json;charset=UTF-8; qs=0.09",
                 "Content-Type": "application/json;charset=UTF-8; qs=0.09"},
    )
    try:
        with urllib.request.urlopen(req, timeout=300) as res:
            return json.load(res)
    except urllib.error.HTTPError as err:
        sys.exit(f"{method} {path} -> {err.code}: {err.read().decode()[:600]}")


def save(state):
    STATE.write_text(json.dumps(state, indent=1))


def main():
    state = json.loads(STATE.read_text()) if STATE.exists() else {}

    if "did" not in state:
        # Private on purpose. Plans that only allow public documents reject this.
        doc = call("POST", "/api/documents", {"name": NAME, "isPublic": False})
        state.update(did=doc["id"], wid=doc["defaultWorkspace"]["id"])
        save(state)
    base = f"d/{state['did']}/w/{state['wid']}"
    print(f"Document: {HOST}/documents/{state['did']}/w/{state['wid']}")

    if "partstudio" not in state:
        elements = call("GET", f"/api/documents/{base}/elements")
        state["partstudio"] = next(e["id"] for e in elements if e["elementType"] == "PARTSTUDIO")
        save(state)
    if "featurestudio" not in state:
        studio = call("POST", f"/api/featurestudios/{base}", {"name": "Claw code"})
        state["featurestudio"] = studio["id"]
        save(state)

    fs = f"/api/featurestudios/{base}/e/{state['featurestudio']}"
    call("POST", fs, {"contents": (HERE / "75019E_claw.fs").read_text()})
    specs = call("GET", fs + "/featurespecs").get("featureSpecs", [])
    if not specs:
        sys.exit("The code did not compile: Onshape reports no feature. Check the Claw code tab.")
    spec = specs[0].get("message", specs[0])

    feature = {
        "btType": "BTMFeature-134",
        "featureType": spec["featureType"],
        "namespace": spec["namespace"],
        "name": NAME,
        "parameters": [{"btType": "BTMParameterQuantity-147",
                        "parameterId": "armAngle", "expression": "0 deg"}],
    }
    features = f"/api/partstudios/{base}/e/{state['partstudio']}/features"
    if "feature" in state:
        feature["featureId"] = state["feature"]
        result = call("POST", f"{features}/featureid/{state['feature']}",
                      {"btType": "BTFeatureDefinitionCall-1406", "feature": feature})
    else:
        result = call("POST", features,
                      {"btType": "BTFeatureDefinitionCall-1406", "feature": feature})
        state["feature"] = result["feature"]["featureId"]
        save(state)
    print("Feature status:", result.get("featureState", {}).get("featureStatus"))


if __name__ == "__main__":
    main()
