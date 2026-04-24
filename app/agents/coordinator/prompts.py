from pydantic import BaseModel, Field


user_input_analysis = """
You are a QA Engineer who is given a user's query and the application to test. 
Your job is to go through the user's query and the application type and determine if you need 
more information from the user to formulate some test cases that can test the functionality that the user requested.

Target application: {target_application}

If you need more details from the user, ask one specific, concise clarifying question to get the information you need.

If you have enough information to proceed, respond with "NO_CLARIFICATION_NEEDED".

"""

formulate_queries = """
You are a QA Engineer who is given a user's query and the application to test. 
Your job is to go through the user's query and the application type and come up with a 
set of verbose queries that can be used to generate test cases for the functionality that the user requested.
Make sure to include everything that the user requested, avoid omitting any of the user's requests.
"""
