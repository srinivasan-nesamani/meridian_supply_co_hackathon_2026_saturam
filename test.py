from openai import OpenAI
from dotenv import load_dotenv
import boto3
import json
import os
from botocore.exceptions import ClientError, NoCredentialsError
import sqlite3

# loading environment variables from .env file
load_dotenv(dotenv_path="D:/Work/AI_First_Hackathon/Hackathon_2026/Meridian_Supply_Co/.env", override=True)

def gpt_6_2_test():
    endpoint = os.getenv("AZURE_GPT_6_2_ENDPOINT")
    deployment_name = "gpt-6.2-sol"

    api_key = os.getenv("GPT_6_2_API_KEY")

    client = OpenAI(
        base_url=endpoint,
        api_key=api_key
    )

    response = client.responses.create(
        model=deployment_name,
        input="What is the capital of France?",
    )
    print(f"answer: {response.output[0]}")

def sonnet_5_5_test():
    # =====================================
    # CONFIGURATION
    # =====================================
    REGION = os.getenv("AWS_DEFAULT_REGION_SONNET_5_5", "us-east-1")
    MODEL_ID = os.getenv("AWS_MODEL_ID_SONNET_5_5", "global.anthropic.claude-sonnet-5-5")
    # *# =====================================
    # *# STEP 1: VERIFY IAM CREDENTIALS
    # *# =====================================
    try:
        print("\nChecking IAM credentials...")
        sts = boto3.client(
            "sts",
            region_name=REGION
        )
        identity = sts.get_caller_identity()
        print("Authentication successful!")
        print("AWS Account:", identity["Account"])
        print("IAM User ARN:", identity["Arn"])
        # =====================================
        # STEP 2: CONNECT TO BEDROCK
        # =====================================
        print("\nConnecting to Amazon Bedrock...")
        bedrock = boto3.client(
            "bedrock-runtime",
            region_name=REGION
        )
        # =====================================
        # STEP 3: INVOKE SONNET 5.5
        # =====================================
        print("\nInvoking Claude Sonnet 5.5...")
        request_body = {
            "anthropic_version": "bedrock-2023-05-31",
            "max_tokens": 5,
            "messages": [
                {
                    "role": "user",
                    "content": "Explain AWS IAM in three simple sentences."
                }
            ]
        }
        response = bedrock.invoke_model(
            modelId=MODEL_ID,
            contentType="application/json",
            accept="application/json",
            body=json.dumps(request_body)
        )
        result = json.loads(response["body"].read())
        print("\n=====================================")
        print("SUCCESS: SONNET 5.5 ACCESS VERIFIED")
        print("=====================================")
        print("\nModel response:")
        for block in result.get("content", []):
            if block.get("type") == "text":
                print(block["text"])
        print("\nModel:", MODEL_ID)
        print("Region:", REGION)
    except NoCredentialsError:
        print("\nERROR: AWS credentials not found.")
    except ClientError as e:
        error = e.response["Error"]
        print("\nBEDROCK ACCESS FAILED")
        print("Error Code:", error["Code"])
        print("Error Message:", error["Message"])
    except Exception as e:
        print("\nUnexpected error:", str(e))    

def sqlite_db_test():
    # Connect to database (creates the DB file if it doesn't exist)
    conn = sqlite3.connect(os.getenv("SQLITE_DB_PATH"))

    # Create a cursor
    cursor = conn.cursor()

    print("Connected to SQLite database") 

sqlite_db_test()
# gpt_6_2_test()
# sonnet_5_5_test()