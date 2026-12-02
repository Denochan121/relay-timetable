
import os
import json
import uuid
import hmac
import boto3
from boto3.dynamodb.conditions import Attr

dynamodb = boto3.resource("dynamodb")

participants_table = dynamodb.Table(
    os.environ["PARTICIPANTS_TABLE"]
)
schedule_table = dynamodb.Table(
    os.environ["SCHEDULE_TABLE"]
)

ADMIN_KEY = os.environ["ADMIN_KEY"]


def response(status, data):
    return {
        "statusCode": status,
        "headers": {
            "Content-Type": "application/json; charset=utf-8"
        },
        "body": json.dumps(
            data, ensure_ascii=False
        )
    }


def scan_all(table):
    items = []
    result = table.scan()

    items.extend(result.get("Items", []))

    while "LastEvaluatedKey" in result:
        result = table.scan(
            ExclusiveStartKey=result["LastEvaluatedKey"]
        )
        items.extend(result.get("Items", []))

    return items


def check_admin(event):
    headers = event.get("headers") or {}
    key = headers.get("x-admin-key", "")

    return hmac.compare_digest(
        str(key), str(ADMIN_KEY)
    )


def save_schedule(assignments):
    with schedule_table.batch_writer() as batch:
        old_items = scan_all(schedule_table)

        for item in old_items:
            batch.delete_item(
                Key={"slotIndex": item["slotIndex"]}
            )

        for item in assignments:
            batch.put_item(Item=item)


def handler(event, context):
    try:
        method = event.get(
            "requestContext", {}
        ).get("http", {}).get("method", "")

        path = event.get("rawPath", "")

        body = event.get("body") or "{}"
        data = json.loads(body)

        # 参加者一覧
        if method == "GET" and path == "/participants":
            people = scan_all(participants_table)

            people.sort(
                key=lambda p: p.get("name", "")
            )

            return response(200, {
                "participants": people
            })

        # 参加希望の登録
        if method == "POST" and path == "/participants":
            name = str(data.get("name", "")).strip()
            slots = data.get("availableSlots", [])

            if not name or len(name) > 50:
                return response(400, {
                    "message": "名前を正しく入力してください"
                })

            if not isinstance(slots, list) or not slots:
                return response(400, {
                    "message": "希望時間を選択してください"
                })

            try:
                slots = sorted(set(int(s) for s in slots))
            except (ValueError, TypeError):
                return response(400, {
                    "message": "希望時間が不正です"
                })

            if any(s < 0 or s >= 72 for s in slots):
                return response(400, {
                    "message": "希望時間が範囲外です"
                })

            people = scan_all(participants_table)

            existing = next(
                (p for p in people if p.get("name") == name),
                None
            )

            participant_id = (
                existing["participantId"]
                if existing else str(uuid.uuid4())
            )

            participants_table.put_item(
                Item={
                    "participantId": participant_id,
                    "name": name,
                    "availableSlots": slots
                }
            )

            return response(200, {
                "message": "登録しました",
                "participantId": participant_id
            })

        # 完成時間割の取得
        if method == "GET" and path == "/schedule":
            items = scan_all(schedule_table)

            assignments = [
                {
                    "slotIndex": int(x["slotIndex"]),
                    "participantId": x["participantId"],
                    "participantName": x["participantName"]
                }
                for x in items
            ]

            assignments.sort(
                key=lambda x: x["slotIndex"]
            )

            return response(200, {
                "assignments": assignments
            })

        # 自動時間割作成
        if method == "POST" and path == "/admin/generate":
            if not check_admin(event):
                return response(401, {
                    "message": "管理者キーが違います"
                })

            people = scan_all(participants_table)

            # 希望時間が少ない参加者から優先
            people.sort(
                key=lambda p: (
                    len(p.get("availableSlots", [])),
                    p.get("name", "")
                )
            )

            slot_owner = {}

            # 最大人数を割り当てるマッチング処理
            def assign(person, visited):
                for slot in sorted(
                    int(s) for s in person.get("availableSlots", [])
                ):
                    if slot in visited:
                        continue

                    visited.add(slot)

                    current = slot_owner.get(slot)

                    if current is None or assign(current, visited):
                        slot_owner[slot] = person
                        return True

                return False

            for person in people:
                assign(person, set())

            assignments = [
                {
                    "slotIndex": slot,
                    "participantId": person["participantId"],
                    "participantName": person["name"]
                }
                for slot, person in slot_owner.items()
            ]

            assignments.sort(
                key=lambda x: x["slotIndex"]
            )

            save_schedule(assignments)

            return response(200, {
                "assigned": len(assignments),
                "unassigned": len(people) - len(assignments)
            })

        # 管理者による手動時間割保存
        if method == "PUT" and path == "/admin/schedule":
            if not check_admin(event):
                return response(401, {
                    "message": "管理者キーが違います"
                })

            assignments = data.get("assignments", [])

            if not isinstance(assignments, list):
                return response(400, {
                    "message": "時間割の形式が不正です"
                })

            people = scan_all(participants_table)
            people_by_id = {
                p["participantId"]: p for p in people
            }

            used_slots = set()
            used_people = set()
            new_assignments = []

            for item in assignments:
                slot = int(item["slotIndex"])
                pid = str(item["participantId"])

                if slot < 0 or slot >= 72:
                    return response(400, {
                        "message": "時間枠が範囲外です"
                    })

                if slot in used_slots or pid in used_people:
                    return response(400, {
                        "message": "同じ時間枠または参加者の重複があります"
                    })

                person = people_by_id.get(pid)

                if person is None:
                    return response(400, {
                        "message": "参加者が見つかりません"
                    })

                if slot not in [
                    int(s) for s in person.get("availableSlots", [])
                ]:
                    return response(400, {
                        "message": person["name"] + "さんの希望時間ではありません"
                    })

                used_slots.add(slot)
                used_people.add(pid)

                new_assignments.append({
                    "slotIndex": slot,
                    "participantId": pid,
                    "participantName": person["name"]
                })

            save_schedule(new_assignments)

            return response(200, {
                "message": "保存しました",
                "assigned": len(new_assignments)
            })

        return response(404, {
            "message": "指定されたAPIが見つかりません"
        })

    except Exception as e:
        print("ERROR:", str(e))

        return response(500, {
            "message": "サーバーエラーが発生しました"
        })

