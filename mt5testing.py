


# # import MetaTrader5 as mt5
# # import os

# # # === INPUT YOUR DETAILS HERE ===
# # MT5_PATH = r"C:\Program Files\MetaTrader 5 EXNESS\terminal64.exe",
# # LOGIN = 81598342,         # your account number
# # PASSWORD = "yVH.2pMzmERXrBB"
# # SERVER = "Exness-MT5Trial10"   # e.g. "Exness-MT5Trial"

# # # === STEP 1: CHECK IF PATH EXISTS ===
# # print("🔍 Checking MT5 path...")

# # # if not os.path.exists(MT5_PATH):
# # #     print("❌ MT5 path is WRONG or file not found!")

# # print("✅ MT5 path is correct")

# # # === STEP 2: INITIALIZE MT5 ===
# # print("\n🔌 Initializing MT5...")

# # if not mt5.initialize(path=MT5_PATH):
# #     print("❌ Initialization failed!")
# #     print("Error:", mt5.last_error())
# #     quit()
# # else:
# #     print("✅ MT5 initialized successfully")

# # # === STEP 3: LOGIN TO ACCOUNT ===
# # print("\n🔐 Attempting login...")

# # authorized = mt5.login(LOGIN, password=PASSWORD, server=SERVER)

# # if not authorized:
# #     print("❌ Login failed!")
# #     print("Error:", mt5.last_error())
# # else:
# #     print("✅ Login successful!")

# #     # === STEP 4: ACCOUNT INFO ===
# #     account_info = mt5.account_info()
# #     if account_info:
# #         print("\n📊 Account Details:")
# #         print("Login:", account_info.login)
# #         print("Balance:", account_info.balance)
# #         print("Equity:", account_info.equity)
# #         print("Server:", account_info.server)
# #     else:
# #         print("⚠️ Could not retrieve account info")

# # # === SHUTDOWN ===
# # mt5.shutdown()
# # print("\n🛑 MT5 connection closed")



# # import MetaTrader5 as mt5

# # path = r"C:\Program Files\MetaTrader 5 EXNESS\terminal64.exe"

# # if mt5.initialize(path=path):
# #     print("✅ Path works!")
# #     mt5.shutdown()
# # else:
# #     print("❌ Still wrong path")
# #     print(mt5.last_error())
    
    
    
import MetaTrader5 as mt5

MT5_PATH = r"C:\Program Files\MetaTrader 5 EXNESS\terminal64.exe"

if mt5.initialize(path=MT5_PATH):
    print("✅ MT5 path is VALID")
    mt5.shutdown()
else:
    print("❌ MT5 path still INVALID")
    print("Error:", mt5.last_error())


# import win32com.client

# def get_shortcut_target(shortcut_path):
#     shell = win32com.client.Dispatch("WScript.Shell")
#     shortcut = shell.CreateShortCut(shortcut_path)
#     return shortcut.Targetpath


# shortcut = r"C:\Users\larry\Desktop\MetaTrader 5 EXNESS.lnk"

# target = get_shortcut_target(shortcut)

# print("MT5 Path:", target)