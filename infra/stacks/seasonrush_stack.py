"""SeasonRushStack. Day 1: storage (inbox bucket + tables). Day 2 adds the API, IngestWorkflow
(Step Functions) and Lambdas; Day 3 adds the morning-plan schedule (PLAN.md §2)."""

import aws_cdk as cdk
from aws_cdk import aws_dynamodb as ddb
from aws_cdk import aws_s3 as s3
from constructs import Construct


class SeasonRushStack(cdk.Stack):
    def __init__(self, scope: Construct, construct_id: str, **kwargs) -> None:
        super().__init__(scope, construct_id, **kwargs)
        cdk.Tags.of(self).add("app", "seasonrush")

        inbox = s3.Bucket(
            self,
            "Inbox",
            encryption=s3.BucketEncryption.S3_MANAGED,
            block_public_access=s3.BlockPublicAccess.BLOCK_ALL,
            enforce_ssl=True,
            removal_policy=cdk.RemovalPolicy.DESTROY,
            auto_delete_objects=True,
            # Privacy: raw voice notes, photos and transcripts are deleted after 30 days.
            lifecycle_rules=[
                s3.LifecycleRule(prefix="inbox/", expiration=cdk.Duration.days(30)),
                s3.LifecycleRule(prefix="transcripts/", expiration=cdk.Duration.days(30)),
                s3.LifecycleRule(prefix="audio/", expiration=cdk.Duration.days(7)),
            ],
            cors=[
                s3.CorsRule(
                    allowed_methods=[s3.HttpMethods.PUT, s3.HttpMethods.GET],
                    allowed_origins=["*"],  # tighten to the Amplify domain on Day 3
                    allowed_headers=["*"],
                    max_age=3000,
                )
            ],
        )

        def table(cid: str, name: str, pk: str, sk: str | None = None) -> ddb.Table:
            return ddb.Table(
                self,
                cid,
                table_name=name,
                partition_key=ddb.Attribute(name=pk, type=ddb.AttributeType.STRING),
                sort_key=ddb.Attribute(name=sk, type=ddb.AttributeType.STRING) if sk else None,
                billing_mode=ddb.BillingMode.PAY_PER_REQUEST,
                point_in_time_recovery_specification=ddb.PointInTimeRecoverySpecification(
                    point_in_time_recovery_enabled=True
                ),
                removal_policy=cdk.RemovalPolicy.DESTROY,
            )

        shops = table("Shops", "seasonrush-shops", "shopId")
        orders = table("Orders", "seasonrush-orders", "shopId", "orderId")
        customers = table("Customers", "seasonrush-customers", "shopId", "phone")

        cdk.CfnOutput(self, "InboxBucketName", value=inbox.bucket_name)
        cdk.CfnOutput(self, "ShopsTable", value=shops.table_name)
        cdk.CfnOutput(self, "OrdersTable", value=orders.table_name)
        cdk.CfnOutput(self, "CustomersTable", value=customers.table_name)
