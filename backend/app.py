# import json
import json
import os
import random
import uuid
import boto3
from decimal import Decimal

if os.environ.get("AWS_SAM_LOCAL"):
    dynamodb = boto3.resource(
        "dynamodb",
        endpoint_url="http://dynamodb-local:8000",
        region_name="ap-south-1",
        aws_access_key_id="local",
        aws_secret_access_key="local",
    )
else:
    dynamodb = boto3.resource("dynamodb")

TABLE_NAME = os.environ.get("TABLE_NAME", "SecretSantaGroups")
table = dynamodb.Table(TABLE_NAME)


def response(status_code, body):
    return {
        "statusCode": status_code,
        "headers": {
            "Content-Type": "application/json",
            "Access-Control-Allow-Origin": "*",
            "Access-Control-Allow-Methods": "GET,POST,OPTIONS",
            "Access-Control-Allow-Headers": "Content-Type",
        },
        "body": json.dumps(body, default=str),
    }


def solve_assignments(participants, exclusions):
    """Finds a valid derangement respecting exclusion pairs [giver, receiver]."""
    blocked = {(pair[0], pair[1]) for pair in exclusions}
    givers = list(participants)
    receivers = list(participants)
    random.shuffle(receivers)

    assignment = {}
    used = set()

    def backtrack(idx):
        if idx == len(givers):
            return True
        giver = givers[idx]
        for receiver in receivers:
            if receiver in used:
                continue
            if giver == receiver or (giver, receiver) in blocked:
                continue
            assignment[giver] = receiver
            used.add(receiver)
            if backtrack(idx + 1):
                return True
            used.remove(receiver)
            del assignment[giver]
        return False

    return assignment if backtrack(0) else None


def lambda_handler(event, context):
    method = event.get("requestContext", {}).get("http", {}).get("method", "")
    path = event.get("rawPath", "")

    if method == "OPTIONS":
        return response(200, {"message": "OK"})

    try:
        body = json.loads(event.get("body") or "{}")
    except json.JSONDecodeError:
        return response(400, {"error": "Invalid JSON body"})

    # 1. Create a new Secret Santa Group
    if method == "POST" and path.endswith("/groups"):
        group_name = body.get("name", "Winter Gift Exchange")
        budget = body.get("budget", "₹1000")
        participants = [p.strip() for p in body.get("participants", []) if p.strip()]
        exclusions = body.get("exclusions", [])  # e.g., [["Alice", "Bob"]]

        if len(participants) < 3:
            return response(400, {"error": "At least 3 participants are required."})

        assignments = solve_assignments(participants, exclusions)
        if not assignments:
            return response(400, {"error": "No valid draw possible with these exclusions."})

        group_id = str(uuid.uuid4())[:8]
        # Generate private secret tokens per participant
        tokens = {p: str(uuid.uuid4())[:6] for p in participants}

        item = {
            "groupId": group_id,
            "name": group_name,
            "budget": budget,
            "participants": participants,
            "exclusions": exclusions,
            "assignments": assignments,
            "tokens": tokens,
            "wishlists": {p: "" for p in participants},
            "droppedOut": [],
        }
        table.put_item(Item=item)
        return response(201, {
            "groupId": group_id,
            "name": group_name,
            "budget": budget,
            "participantLinks": tokens,
        })

    # 2. Reveal Match & View Receiver's Wishlist using Secret Token
    if method == "GET" and "/reveal/" in path:
        parts = path.strip("/").split("/")
        group_id, token = parts[-2], parts[-1]

        res = table.get_item(Key={"groupId": group_id})
        item = res.get("Item")
        if not item:
            return response(404, {"error": "Group not found"})

        giver = next((p for p, t in item["tokens"].items() if t == token), None)
        if not giver:
            return response(403, {"error": "Invalid secret token"})

        if giver in item.get("droppedOut", []):
            return response(400, {"error": "This participant has dropped out."})

        receiver = item["assignments"][giver]
        return response(200, {
            "groupName": item["name"],
            "budget": item["budget"],
            "you": giver,
            "yourWishlist": item["wishlists"].get(giver, ""),
            "assignedTo": receiver,
            "receiverWishlist": item["wishlists"].get(receiver, "No wishlist added yet."),
        })

    # 3. Update Your Own Private Wishlist
    if method == "POST" and path.endswith("/wishlist"):
        group_id = body.get("groupId")
        token = body.get("token")
        wishlist_text = body.get("wishlist", "").strip()

        res = table.get_item(Key={"groupId": group_id})
        item = res.get("Item")
        if not item:
            return response(404, {"error": "Group not found"})

        giver = next((p for p, t in item["tokens"].items() if t == token), None)
        if not giver:
            return response(403, {"error": "Invalid secret token"})

        item["wishlists"][giver] = wishlist_text
        table.put_item(Item=item)
        return response(200, {"message": "Wishlist saved privately!"})

    # 4. Handle Late Dropout Without Exposing Other Pairs
    if method == "POST" and path.endswith("/dropout"):
        group_id = body.get("groupId")
        dropout_person = body.get("participant", "").strip()

        res = table.get_item(Key={"groupId": group_id})
        item = res.get("Item")
        if not item:
            return response(404, {"error": "Group not found"})

        assignments = item["assignments"]
        if dropout_person not in assignments:
            return response(400, {"error": "Participant not active in draw."})

        # Find who had to buy for the dropout, and who the dropout had to buy for
        giver_to_dropout = next(g for g, r in assignments.items() if r == dropout_person)
        receiver_from_dropout = assignments[dropout_person]

        # Re-route edge: giver_to_dropout now buys for receiver_from_dropout
        if giver_to_dropout == receiver_from_dropout:
            return response(400, {"error": "Cannot resolve 2-person loop; full redraw required."})

        assignments[giver_to_dropout] = receiver_from_dropout
        del assignments[dropout_person]

        dropped = item.get("droppedOut", [])
        dropped.append(dropout_person)

        item["assignments"] = assignments
        item["droppedOut"] = dropped
        table.put_item(Item=item)

        return response(200, {
            "message": f"{dropout_person} removed. Assignments seamlessly patched without revealing any pairs!"
        })

    return response(404, {"error": "Route not found"})



# import os
# import random
# import uuid
# import boto3
# from decimal import Decimal

# dynamodb = boto3.resource(
#     "dynamodb",
#     endpoint_url="http://docker.internal",
#     region_name="ap-south-1",
#     aws_access_key_id="local",
#     aws_secret_access_key="local",

# )
# TABLE_NAME = os.environ.get("TABLE_NAME", "SecretSantaGroups")
# table = dynamodb.Table(TABLE_NAME)


# def response(status_code, body):
#     return {
#         "statusCode": status_code,
#         "headers": {
#             "Content-Type": "application/json",
#             "Access-Control-Allow-Origin": "*",
#             "Access-Control-Allow-Methods": "GET,POST,OPTIONS",
#             "Access-Control-Allow-Headers": "Content-Type",
#         },
#         "body": json.dumps(body, default=str),
#     }


# def solve_assignments(participants, exclusions):
#     """Finds a valid derangement respecting exclusion pairs [giver, receiver]."""
#     blocked = {(pair[0], pair[1]) for pair in exclusions}
#     givers = list(participants)
#     receivers = list(participants)
#     random.shuffle(receivers)

#     assignment = {}
#     used = set()

#     def backtrack(idx):
#         if idx == len(givers):
#             return True
#         giver = givers[idx]
#         for receiver in receivers:
#             if receiver in used:
#                 continue
#             if giver == receiver or (giver, receiver) in blocked:
#                 continue
#             assignment[giver] = receiver
#             used.add(receiver)
#             if backtrack(idx + 1):
#                 return True
#             used.remove(receiver)
#             del assignment[giver]
#         return False

#     return assignment if backtrack(0) else None


# def lambda_handler(event, context):
#     method = event.get("requestContext", {}).get("http", {}).get("method", "")
#     path = event.get("rawPath", "")

#     if method == "OPTIONS":
#         return response(200, {"message": "OK"})

#     try:
#         body = json.loads(event.get("body") or "{}")
#     except json.JSONDecodeError:
#         return response(400, {"error": "Invalid JSON body"})

#     # 1. Create a new Secret Santa Group
#     if method == "POST" and path.endswith("/groups"):
#         group_name = body.get("name", "Winter Gift Exchange")
#         budget = body.get("budget", "₹1000")
#         participants = [p.strip() for p in body.get("participants", []) if p.strip()]
#         exclusions = body.get("exclusions", [])  # e.g., [["Alice", "Bob"]]

#         if len(participants) < 3:
#             return response(400, {"error": "At least 3 participants are required."})

#         assignments = solve_assignments(participants, exclusions)
#         if not assignments:
#             return response(400, {"error": "No valid draw possible with these exclusions."})

#         group_id = str(uuid.uuid4())[:8]
#         # Generate private secret tokens per participant
#         tokens = {p: str(uuid.uuid4())[:6] for p in participants}

#         item = {
#             "groupId": group_id,
#             "name": group_name,
#             "budget": budget,
#             "participants": participants,
#             "exclusions": exclusions,
#             "assignments": assignments,
#             "tokens": tokens,
#             "wishlists": {p: "" for p in participants},
#             "droppedOut": [],
#         }
#         table.put_item(Item=item)
#         return response(201, {
#             "groupId": group_id,
#             "name": group_name,
#             "budget": budget,
#             "participantLinks": tokens,
#         })

#     # 2. Reveal Match & View Receiver's Wishlist using Secret Token
#     if method == "GET" and "/reveal/" in path:
#         parts = path.strip("/").split("/")
#         group_id, token = parts[-2], parts[-1]

#         res = table.get_item(Key={"groupId": group_id})
#         item = res.get("Item")
#         if not item:
#             return response(404, {"error": "Group not found"})

#         giver = next((p for p, t in item["tokens"].items() if t == token), None)
#         if not giver:
#             return response(403, {"error": "Invalid secret token"})

#         if giver in item.get("droppedOut", []):
#             return response(400, {"error": "This participant has dropped out."})

#         receiver = item["assignments"][giver]
#         return response(200, {
#             "groupName": item["name"],
#             "budget": item["budget"],
#             "you": giver,
#             "yourWishlist": item["wishlists"].get(giver, ""),
#             "assignedTo": receiver,
#             "receiverWishlist": item["wishlists"].get(receiver, "No wishlist added yet."),
#         })

#     # 3. Update Your Own Private Wishlist
#     if method == "POST" and path.endswith("/wishlist"):
#         group_id = body.get("groupId")
#         token = body.get("token")
#         wishlist_text = body.get("wishlist", "").strip()

#         res = table.get_item(Key={"groupId": group_id})
#         item = res.get("Item")
#         if not item:
#             return response(404, {"error": "Group not found"})

#         giver = next((p for p, t in item["tokens"].items() if t == token), None)
#         if not giver:
#             return response(403, {"error": "Invalid secret token"})

#         item["wishlists"][giver] = wishlist_text
#         table.put_item(Item=item)
#         return response(200, {"message": "Wishlist saved privately!"})

#     # 4. Handle Late Dropout Without Exposing Other Pairs
#     if method == "POST" and path.endswith("/dropout"):
#         group_id = body.get("groupId")
#         dropout_person = body.get("participant", "").strip()

#         res = table.get_item(Key={"groupId": group_id})
#         item = res.get("Item")
#         if not item:
#             return response(404, {"error": "Group not found"})

#         assignments = item["assignments"]
#         if dropout_person not in assignments:
#             return response(400, {"error": "Participant not active in draw."})

#         # Find who had to buy for the dropout, and who the dropout had to buy for
#         giver_to_dropout = next(g for g, r in assignments.items() if r == dropout_person)
#         receiver_from_dropout = assignments[dropout_person]

#         # Re-route edge: giver_to_dropout now buys for receiver_from_dropout
#         if giver_to_dropout == receiver_from_dropout:
#             return response(400, {"error": "Cannot resolve 2-person loop; full redraw required."})

#         assignments[giver_to_dropout] = receiver_from_dropout
#         del assignments[dropout_person]

#         dropped = item.get("droppedOut", [])
#         dropped.append(dropout_person)

#         item["assignments"] = assignments
#         item["droppedOut"] = dropped
#         table.put_item(Item=item)

#         return response(200, {
#             "message": f"{dropout_person} removed. Assignments seamlessly patched without revealing any pairs!"
#         })

#     return response(404, {"error": "Route not found"})
