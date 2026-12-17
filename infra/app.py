"""CDK entry point:  cd infra && npx aws-cdk@2 deploy SeasonRushStack"""

import os

import aws_cdk as cdk
from stacks.seasonrush_stack import SeasonRushStack

app = cdk.App()
SeasonRushStack(
    app,
    "SeasonRushStack",
    env=cdk.Environment(
        account=os.environ.get("CDK_DEFAULT_ACCOUNT"),
        region=os.environ.get("SEASONRUSH_REGION", os.environ.get("CDK_DEFAULT_REGION")),
    ),
    description="Season Rush: order manager for tailors in wedding season",
)
app.synth()
