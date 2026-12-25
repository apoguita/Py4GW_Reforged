"""The databases under one name."""

from py4gw.engine.basics.storage.database.DBMgr import DBMgr
from py4gw.engine.systems.accounts.account_database import Account


class Database:
    """Project database namespace."""

    DBMgr = DBMgr
    Account = Account
