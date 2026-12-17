from datetime import datetime
import pytz
from werkzeug.security import generate_password_hash

IST = pytz.timezone('Asia/Kolkata')


def run_user_migration(db):
    """Ensure the kaif@admin super-admin user exists in MongoDB."""
    try:
        existing = db.users.find_one({"username": "kaif@admin"})
        if not existing:
            # Determine next USR ID
            user_id = "USR005"
            if db.users.find_one({"_id": user_id}):
                count = db.users.count_documents({}) + 1
                user_id = f"USR{count:03d}"
                while db.users.find_one({"_id": user_id}):
                    count += 1
                    user_id = f"USR{count:03d}"

            db.users.insert_one({
                "_id": user_id,
                "username": "kaif@admin",
                "displayName": "Kaif Admin",
                "email": "kaif.admin@splitpay.app",
                "userType": "sa",
                "phone": "919443417414",
                "avatar": "",
                "password": generate_password_hash("kaif@123"),
                "createdAt": datetime.now(IST).isoformat()
            })
            print("User migration complete: created kaif@admin.")
        else:
            updates = {}
            if existing.get("userType") != "sa":
                updates["userType"] = "sa"
            if existing.get("phone") != "919443417414":
                updates["phone"] = "919443417414"
            if updates:
                db.users.update_one({"_id": existing["_id"]}, {"$set": updates})
            print("User migration complete: kaif@admin already exists.")
    except Exception as e:
        print(f"User migration failed: {e}")
