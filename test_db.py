from pymongo import MongoClient

url = "mongodb://webgis_user:308759@114.215.180.94:27017/webgis_profile?authSource=admin"
client = MongoClient(url, serverSelectionTimeoutMS=3000)
print(client.admin.command("ping"))
