#!/usr/bin/env python3
"""Generate a minimal unencrypted Signal Desktop db.sqlite + desktopdir layout
for signalbackup-tools --rawdesktopdb ... --exportdesktophtml.
Usage: python3 -I make_desktop_db.py <outdir>
Creates <outdir>/db.sqlite and <outdir>/desktop/{attachments.noindex,stickers.noindex}/..."""
import json, os, sqlite3, sys

out = sys.argv[1]
desk = os.path.join(out, "desktop")
os.makedirs(os.path.join(desk, "attachments.noindex", "ab"), exist_ok=True)
os.makedirs(os.path.join(desk, "stickers.noindex", "cd"), exist_ok=True)
os.makedirs(os.path.join(desk, "sql"), exist_ok=True)
dbp = os.path.join(out, "db.sqlite")
if os.path.exists(dbp):
    os.remove(dbp)

# tiny 1x1 PNG
PNG = bytes.fromhex("89504e470d0a1a0a0000000d4948445200000001000000010806000000"
                    "1f15c4890000000d49444154789c6360f8cfc0f01f0005000201e2"
                    "21bc330000000049454e44ae426082")
# tiny webp-ish payload for the sticker (content is opaque for the tool)
WEBP = b"RIFF\x1a\x00\x00\x00WEBPVP8L\x0d\x00\x00\x00/\x00\x00\x00\x10\x07\x10\x11\x11\x88\x88\xfe\x07\x00"
ATT_PATH = "ab/abcdef0123456789"
STK_PATH = "cd/cdef0123456789ab"
open(os.path.join(desk, "attachments.noindex", ATT_PATH), "wb").write(PNG)
open(os.path.join(desk, "stickers.noindex", STK_PATH), "wb").write(WEBP)

SELF_UUID = "11111111-1111-4111-8111-111111111111"
PEER_UUID = "22222222-2222-4222-8222-222222222222"
SELF_CID = "c0000000-0000-4000-8000-000000000001"
PEER_CID = "c0000000-0000-4000-8000-000000000002"
PACK_ID = "0123456789abcdef0123456789abcdef"
PACK_KEY = "AAECAwQFBgcICQoLDA0ODxAREhMUFRYXGBkaGxwdHh8="  # 32 bytes b64

c = sqlite3.connect(dbp)
c.executescript("""
CREATE TABLE items(id STRING PRIMARY KEY ASC, json TEXT);
CREATE TABLE sessions(id TEXT PRIMARY KEY, conversationId TEXT, ourServiceId TEXT, serviceId TEXT, json TEXT);
CREATE TABLE identityKeys(id STRING PRIMARY KEY ASC, json TEXT);
CREATE TABLE conversations(id STRING PRIMARY KEY ASC, json TEXT, active_at INTEGER, type STRING,
  members TEXT, name TEXT, profileName TEXT, profileFamilyName TEXT, profileFullName TEXT,
  e164 TEXT, serviceId TEXT, groupId TEXT, profileLastFetchedAt INTEGER, expireTimerVersion INTEGER NOT NULL DEFAULT 1);
CREATE TABLE messages(rowid INTEGER PRIMARY KEY ASC, id STRING UNIQUE, json TEXT, readStatus INTEGER,
  expires_at INTEGER, sent_at INTEGER, schemaVersion INTEGER, conversationId STRING, received_at INTEGER,
  source STRING, hasAttachments INTEGER, hasFileAttachments INTEGER, hasVisualMediaAttachments INTEGER,
  expireTimer INTEGER, expirationStartTimestamp INTEGER, type STRING, body TEXT, messageTimer INTEGER,
  messageTimerStart INTEGER, messageTimerExpiresAt INTEGER, isErased INTEGER, isViewOnce INTEGER,
  sourceServiceId TEXT, serverGuid STRING NULL, sourceDevice INTEGER, storyId STRING, isStory INTEGER,
  isChangeCreatedByUs INTEGER NOT NULL DEFAULT 0, isTimerChangeFromSync INTEGER DEFAULT 0,
  shouldAffectActivity INTEGER, shouldAffectPreview INTEGER, isUserInitiatedMessage INTEGER,
  isGroupLeaveEvent INTEGER, isGroupLeaveEventFromOther INTEGER, seenStatus NUMBER default 0,
  storyDistributionListId STRING, expiresAt INT, isAddressableMessage INTEGER, timestamp INTEGER,
  received_at_ms INTEGER, unidentifiedDeliveryReceived INTEGER, serverTimestamp INTEGER, source_e164 TEXT);
CREATE TABLE message_attachments(messageId TEXT NOT NULL REFERENCES messages(id) ON DELETE CASCADE,
  editHistoryIndex INTEGER NOT NULL, attachmentType TEXT NOT NULL, orderInMessage INTEGER NOT NULL,
  conversationId TEXT NOT NULL, sentAt INTEGER NOT NULL, clientUuid TEXT, size INTEGER NOT NULL,
  contentType TEXT NOT NULL, path TEXT, localKey TEXT, plaintextHash TEXT, caption TEXT, fileName TEXT,
  blurHash TEXT, height INTEGER, width INTEGER, digest TEXT, key TEXT, iv TEXT, flags INTEGER,
  keyVersion INTEGER, version INTEGER, pending INTEGER, isCorrupted INTEGER, transitCdnKey TEXT,
  transitCdnNumber INTEGER, transitCdnUploadTimestamp INTEGER, backupMediaName TEXT, backupCdnNumber INTEGER,
  incrementalMac TEXT, incrementalMacChunkSize INTEGER, isReencryptableToSameDigest INTEGER,
  reencryptionIv TEXT, reencryptionKey TEXT, reencryptionDigest TEXT, thumbnailPath TEXT, thumbnailSize INTEGER,
  thumbnailContentType TEXT, thumbnailLocalKey TEXT, thumbnailVersion INTEGER,
  PRIMARY KEY (messageId, editHistoryIndex, attachmentType, orderInMessage));
CREATE TABLE reactions(conversationId STRING, emoji STRING, fromId STRING, messageReceivedAt INTEGER,
  targetAuthorAci STRING, targetTimestamp INTEGER, unread INTEGER, messageId STRING, timestamp NUMBER);
CREATE TABLE sticker_packs(id TEXT PRIMARY KEY, key TEXT NOT NULL, author STRING, coverStickerId INTEGER,
  createdAt INTEGER, downloadAttempts INTEGER, installedAt INTEGER, lastUsed INTEGER, status STRING,
  stickerCount INTEGER, title STRING, attemptedStatus STRING, position INTEGER DEFAULT 0 NOT NULL,
  storageID STRING, storageVersion INTEGER, storageUnknownFields BLOB, storageNeedsSync INTEGER DEFAULT 0 NOT NULL);
CREATE TABLE stickers(id INTEGER NOT NULL, packId TEXT NOT NULL, emoji STRING, height INTEGER,
  isCoverOnly INTEGER, lastUsed INTEGER, path STRING, width INTEGER, version INTEGER NOT NULL DEFAULT 1,
  localKey TEXT, size INTEGER, PRIMARY KEY (id, packId));
""")

T0 = 1700000000000
def j(o): return json.dumps(o, ensure_ascii=False)

# conversations
self_conv = {"id": SELF_CID, "type": "private", "serviceId": SELF_UUID, "e164": "+15550000000",
             "profileName": "Me", "profileFullName": "Me", "messageCount": 0, "color": "A100"}
peer_conv = {"id": PEER_CID, "type": "private", "serviceId": PEER_UUID, "e164": "+15551111111",
             "profileName": "Alice", "profileFamilyName": "Peer", "profileFullName": "Alice Peer",
             "name": "Alice", "messageCount": 5, "sentMessageCount": 2, "color": "A110",
             "profileSharing": True, "expireTimer": 0}
for conv in (self_conv, peer_conv):
    c.execute("INSERT INTO conversations(id,json,active_at,type,name,profileName,profileFamilyName,"
              "profileFullName,e164,serviceId) VALUES (?,?,?,?,?,?,?,?,?,?)",
              (conv["id"], j(conv), T0, "private", conv.get("name"), conv["profileName"],
               conv.get("profileFamilyName"), conv["profileFullName"], conv["e164"], conv["serviceId"]))
c.execute("INSERT INTO identityKeys VALUES (?,?)", (PEER_UUID, j({"id": PEER_UUID,
          "publicKey": "BQAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA", "firstUse": True,
          "timestamp": T0, "verified": 0, "nonblockingApproval": False})))
c.execute("INSERT INTO sessions VALUES (?,?,?,?,?)", (SELF_UUID + ":" + PEER_UUID + ".1", PEER_CID, SELF_UUID, PEER_UUID, "{}"))
c.execute("INSERT INTO items VALUES (?,?)", ("uuid_id", j({"id": "uuid_id", "value": SELF_UUID + ".1"})))
c.execute("INSERT INTO items VALUES (?,?)", ("number_id", j({"id": "number_id", "value": "+15550000000.1"})))
c.execute("INSERT INTO items VALUES (?,?)", ("version", j({"id": "version", "value": "7.40.0"})))

def msg(n, typ, body, extra=None, src=None):
    mid = "m0000000-0000-4000-8000-00000000000%d" % n
    t = T0 + n * 60000
    o = {"id": mid, "conversationId": PEER_CID, "type": typ, "body": body, "sent_at": t,
         "received_at": t, "received_at_ms": t + 5, "timestamp": t, "attachments": [],
         "schemaVersion": 14, "readStatus": 0, "seenStatus": 2}
    if typ == "incoming":
        o.update({"source": "+15551111111", "sourceServiceId": PEER_UUID, "sourceDevice": 1,
                  "serverTimestamp": t + 1, "unidentifiedDeliveryReceived": True})
    else:
        o.update({"sourceServiceId": SELF_UUID, "source": "+15550000000",
                  "sendStateByConversationId": {PEER_CID: {"status": "Read", "updatedAt": t + 10},
                                                SELF_CID: {"status": "Sent", "updatedAt": t}}})
    if extra:
        o.update(extra)
    c.execute("INSERT INTO messages(id,json,sent_at,conversationId,received_at,source,hasAttachments,"
              "type,body,isErased,isViewOnce,sourceServiceId,serverGuid,sourceDevice,isStory,seenStatus,"
              "timestamp,received_at_ms,expireTimer,readStatus) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
              (mid, j(o), t, PEER_CID, t, o.get("source"), 1 if o["attachments"] else 0, typ, body, 0, 0,
               o.get("sourceServiceId"), "g%d" % n if typ == "incoming" else None, 1, 0, 2, t, t + 5, None, 0))
    return mid, t

m1, t1 = msg(1, "incoming", "Hello from Alice FUZZSEED_BODY_ONE",
             {"reactions": [{"emoji": "\U0001F44D", "fromId": SELF_CID, "targetAuthorAci": PEER_UUID,
                             "targetTimestamp": T0 + 60000, "timestamp": T0 + 200000}]})
c.execute("INSERT INTO reactions VALUES (?,?,?,?,?,?,?,?,?)",
          (PEER_CID, "\U0001F44D", SELF_CID, t1, PEER_UUID, t1, 0, m1, T0 + 200000))
m2, t2 = msg(2, "outgoing", "Hi Alice, replying FUZZSEED_BODY_TWO",
             {"quote": {"id": t1, "authorAci": PEER_UUID, "text": "Hello from Alice FUZZSEED_BODY_ONE",
                        "attachments": [], "bodyRanges": [], "referencedMessageNotFound": False,
                        "isGiftBadge": False, "isViewOnce": False, "type": 0}})
att = {"contentType": "image/png", "size": len(PNG), "path": ATT_PATH, "fileName": "pixel.png",
       "width": 1, "height": 1, "version": 1}
m3, t3 = msg(3, "incoming", "A picture FUZZSEED_BODY_THREE", {"attachments": [att], "hasAttachments": 1})
c.execute("INSERT INTO message_attachments(messageId,editHistoryIndex,attachmentType,orderInMessage,"
          "conversationId,sentAt,size,contentType,path,fileName,height,width,version,pending) "
          "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
          (m3, -1, "attachment", 0, PEER_CID, t3, len(PNG), "image/png", ATT_PATH, "pixel.png", 1, 1, 1, 0))
stk = {"packId": PACK_ID, "packKey": PACK_KEY, "stickerId": 0, "emoji": "\U0001F600",
       "data": {"contentType": "image/webp", "size": len(WEBP), "path": STK_PATH, "width": 1, "height": 1, "version": 1}}
m4, t4 = msg(4, "outgoing", None, {"sticker": stk})
c.execute("INSERT INTO message_attachments(messageId,editHistoryIndex,attachmentType,orderInMessage,"
          "conversationId,sentAt,size,contentType,path,height,width,version,pending) "
          "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
          (m4, -1, "sticker", 0, PEER_CID, t4, len(WEBP), "image/webp", "../stickers.noindex/" + STK_PATH, 1, 1, 1, 0))
c.execute("INSERT INTO sticker_packs(id,key,author,coverStickerId,createdAt,installedAt,status,stickerCount,title) "
          "VALUES (?,?,?,?,?,?,?,?,?)", (PACK_ID, PACK_KEY, "Fuzz Author", 0, T0, T0, "installed", 1, "Fuzz Pack"))
c.execute("INSERT INTO stickers(id,packId,emoji,height,isCoverOnly,lastUsed,path,width,version,localKey,size) "
          "VALUES (?,?,?,?,?,?,?,?,?,?,?)", (0, PACK_ID, "\U0001F600", 1, 0, T0, STK_PATH, 1, 1, None, len(WEBP)))
msg(5, "incoming", "Last text FUZZSEED_BODY_FIVE")
c.commit()
c.execute("VACUUM")
c.close()
print(dbp, os.path.getsize(dbp))
