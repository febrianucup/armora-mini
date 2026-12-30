from app.tools.tools_search import check_status, search_impact, search_legal_basis, search_regulations

print("search:", search_regulations.invoke("UU 13/2003"))
print("status:", check_status.invoke("uu-13-2003"))
print("legal_basis:", search_legal_basis.invoke({"regulation_key": "pp-35-2021", "max_depth": 2}))
print("impact:", search_impact.invoke({"regulation_key": "uu-13-2003", "max_depth": 2}))
