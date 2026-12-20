"""SeasonRushStack (PLAN.md §2).

Day 1: storage (inbox bucket + tables).
Day 2: HTTP API -> api Lambda; IngestWorkflow state machine (Transcribe -> Claude -> capacity).
Day 3: morning-plan Lambda (Claude summary + Polly audio) on an EventBridge Scheduler at 07:00 IST;
       Claude also writes customer updates from the API Lambda.

Context (-c key=value): pin=1234 (shared shop PIN), demoToday=2026-12-17 (demo clock),
bedrockRegion=us-east-1, extractModel=anthropic.claude-opus-5-5.
Plan B (docs/PLAN_B.md): stt=sarvam (instead of Transcribe), llm=anthropic (instead of Bedrock),
hosting=lambda (instead of CloudFront).
"""

import shutil
from pathlib import Path

import aws_cdk as cdk
from aws_cdk import aws_apigatewayv2 as apigw
from aws_cdk import aws_apigatewayv2_integrations as integrations
from aws_cdk import aws_cloudfront as cloudfront
from aws_cdk import aws_cloudfront_origins as origins
from aws_cdk import aws_dynamodb as ddb
from aws_cdk import aws_iam as iam
from aws_cdk import aws_lambda as lambda_
from aws_cdk import aws_logs as logs
from aws_cdk import aws_s3 as s3
from aws_cdk import aws_s3_deployment as s3deploy
from aws_cdk import aws_scheduler as scheduler
from aws_cdk import aws_scheduler_targets as targets
from aws_cdk import aws_stepfunctions as sfn
from aws_cdk import aws_stepfunctions_tasks as tasks
from constructs import Construct
from lambda_build import build_layer

ROOT = Path(__file__).resolve().parents[2]
BACKEND = ROOT / "backend"
WEB_DIST = ROOT / "web" / "dist"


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

        # ------------------------------------------------------------------ Lambdas (Day 2)
        ctx = self.node.try_get_context
        deps = lambda_.LayerVersion(
            self,
            "Deps",
            code=lambda_.Code.from_asset(build_layer()),
            compatible_runtimes=[lambda_.Runtime.PYTHON_3_12],
            description="anthropic[bedrock], boto3, tzdata",
        )
        code = lambda_.Code.from_asset(
            str(BACKEND), exclude=["tests", "tests/*", "**/__pycache__", "**/*.pyc"]
        )
        stt, llm = ctx("stt") or "transcribe", ctx("llm") or "bedrock"
        if stt not in ("transcribe", "gemini", "sarvam") or llm not in ("bedrock", "gemini", "anthropic"):
            raise ValueError(f"unknown provider: stt={stt} llm={llm}")
        plan_b_keys = [k for k, on in (("GEMINI_API_KEY", "gemini" in (stt, llm)),
                                       ("SARVAM_API_KEY", stt == "sarvam"),
                                       ("ANTHROPIC_API_KEY", llm == "anthropic")) if on]  # fmt: skip
        env = {
            "STT_PROVIDER": stt,
            "LLM_PROVIDER": llm,
            "KEYS_PREFIX": "/seasonrush/" if plan_b_keys else "",
            "SHOPS_TABLE": shops.table_name,
            "ORDERS_TABLE": orders.table_name,
            "INBOX_BUCKET": inbox.bucket_name,
            "SEASONRUSH_REGION": self.region,
            "BEDROCK_REGION": ctx("bedrockRegion") or "us-east-1",
            "EXTRACT_MODEL": ctx("extractModel") or "anthropic.claude-opus-5-5",
            "TODAY": ctx("demoToday") or "",
        }

        def fn(cid: str, handler: str, timeout_s: int, memory: int) -> lambda_.Function:
            return lambda_.Function(
                self,
                cid,
                runtime=lambda_.Runtime.PYTHON_3_12,
                handler=handler,
                code=code,
                layers=[deps],
                timeout=cdk.Duration.seconds(timeout_s),
                memory_size=memory,
                environment=env,
                log_group=logs.LogGroup(
                    self,
                    f"{cid}Logs",
                    retention=logs.RetentionDays.TWO_WEEKS,
                    removal_policy=cdk.RemovalPolicy.DESTROY,
                ),
            )

        # Transcribe polls up to 3 min; Claude extraction ~30-90 s. Step Functions retries.
        ingest_fn = fn("IngestStep", "handlers.ingest.handler", 300, 1024)
        for t in (shops, orders):
            t.grant_read_write_data(ingest_fn)
        inbox.grant_read_write(ingest_fn)  # Transcribe reads media / writes output as the caller
        if stt == "transcribe":
            ingest_fn.add_to_role_policy(
                iam.PolicyStatement(
                    actions=["transcribe:StartTranscriptionJob", "transcribe:GetTranscriptionJob"],
                    resources=["*"],
                )
            )
        # Claude via the Bedrock Mantle endpoint (AWS managed policy: read + create inference).
        bedrock = iam.ManagedPolicy.from_aws_managed_policy_name("AmazonBedrockMantleInferenceAccess")

        def allow_ai(f: lambda_.Function) -> None:
            if llm == "bedrock":
                f.role.add_managed_policy(bedrock)
            for key in plan_b_keys:  # SecureStrings created by scripts/put_keys.py
                f.add_to_role_policy(
                    iam.PolicyStatement(
                        actions=["ssm:GetParameter"],
                        resources=[
                            self.format_arn(
                                service="ssm", resource="parameter", resource_name=f"seasonrush/{key}"
                            )
                        ],
                    )
                )

        allow_ai(ingest_fn)

        # ------------------------------------------------------------------ IngestWorkflow
        def step(name: str, result_path: str | None = "$") -> tasks.LambdaInvoke:
            return tasks.LambdaInvoke(
                self,
                name.title(),
                lambda_function=ingest_fn,
                payload=sfn.TaskInput.from_object({"step": name, "state": sfn.JsonPath.object_at("$")}),
                payload_response_only=True,
                result_path=result_path,
                retry_on_service_exceptions=True,
            )

        fail = step("fail", result_path=sfn.JsonPath.DISCARD).next(sfn.Fail(self, "Failed"))
        transcribe = step("transcribe")
        extract = step("extract")
        extract.add_retry(errors=["RateLimitError", "InternalServerError", "APITimeoutError"], max_attempts=2)
        check = step("check")
        for t in (transcribe, extract, check):
            t.add_catch(fail, result_path="$.error")
        tail = extract.next(check).next(sfn.Succeed(self, "DraftReady"))
        definition = (
            sfn.Choice(self, "Voice note?")
            .when(sfn.Condition.string_equals("$.kind", "voice"), transcribe.next(extract))
            .otherwise(tail)
        )
        workflow = sfn.StateMachine(
            self,
            "IngestWorkflow",
            definition_body=sfn.DefinitionBody.from_chainable(definition),
            timeout=cdk.Duration.minutes(10),
            tracing_enabled=True,
        )

        # ------------------------------------------------------------------ Morning plan (Day 3)
        morning_fn = fn("Morning", "handlers.morning.handler", 120, 512)
        for t in (shops, orders):
            t.grant_read_write_data(morning_fn)
        inbox.grant_put(morning_fn)  # audio/<date>.mp3
        allow_ai(morning_fn)
        morning_fn.add_to_role_policy(
            iam.PolicyStatement(actions=["polly:SynthesizeSpeech"], resources=["*"])
        )
        scheduler.Schedule(
            self,
            "MorningAt7",
            schedule=scheduler.ScheduleExpression.cron(
                minute="0", hour="7", time_zone=cdk.TimeZone.ASIA_KOLKATA
            ),
            target=targets.LambdaInvoke(morning_fn),
            description="Season Rush morning plan, 07:00 India time",
        )

        # ------------------------------------------------------------------ HTTP API
        api_fn = fn("Api", "handlers.api.handler", 29, 512)
        api_fn.add_environment("STATE_MACHINE_ARN", workflow.state_machine_arn)
        api_fn.add_environment("SHOP_PIN", ctx("pin") or "")
        api_fn.add_environment("MORNING_FUNCTION", morning_fn.function_name)
        api_fn.add_environment("MESSAGE_TIMEOUT_S", "8")  # three models must stay inside API Gateway's 29 s
        for t in (shops, orders):
            t.grant_read_write_data(api_fn)
        inbox.grant_put(api_fn)  # presigned PUT URLs are signed with this role
        inbox.grant_read(api_fn)  # presigned GET for the morning audio
        workflow.grant_start_execution(api_fn)
        morning_fn.grant_invoke(api_fn)
        allow_ai(api_fn)  # customer messages (Notify)

        http = apigw.HttpApi(
            self,
            "HttpApi",
            cors_preflight=apigw.CorsPreflightOptions(
                allow_origins=["*"],
                allow_methods=[apigw.CorsHttpMethod.GET, apigw.CorsHttpMethod.POST, apigw.CorsHttpMethod.PUT],
                allow_headers=["content-type", "x-pin"],
                max_age=cdk.Duration.hours(1),
            ),
        )
        target = integrations.HttpLambdaIntegration("ApiIntegration", api_fn)
        for method, path in (
            ("GET", "/shop"),
            ("POST", "/uploads"),
            ("POST", "/ingest"),
            ("GET", "/orders"),
            ("GET", "/orders/{id}"),
            ("POST", "/orders/{id}/confirm"),
            ("POST", "/check"),
            ("PUT", "/shop"),
            ("GET", "/today"),
            ("POST", "/morning"),
            ("GET", "/pulse"),
            ("POST", "/orders/{id}/notify"),
            ("POST", "/orders/{id}/status"),
            ("POST", "/orders/{id}/progress"),
        ):
            http.add_routes(path=path, methods=[apigw.HttpMethod(method)], integration=target)

        cdk.CfnOutput(self, "ApiUrl", value=http.api_endpoint)
        if ctx("hosting") == "lambda":
            self._web_lambda(http, code)
        else:
            self._web(http.api_endpoint)
        cdk.CfnOutput(self, "StateMachineArn", value=workflow.state_machine_arn)
        cdk.CfnOutput(self, "InboxBucketName", value=inbox.bucket_name)
        cdk.CfnOutput(self, "ShopsTable", value=shops.table_name)
        cdk.CfnOutput(self, "OrdersTable", value=orders.table_name)
        cdk.CfnOutput(self, "CustomersTable", value=customers.table_name)

    def _web_lambda(self, http: apigw.HttpApi, code: lambda_.Code) -> None:
        """The PWA from a Lambda on the API's own HTTPS address. API routes win over /{proxy+}."""
        if not (WEB_DIST / "index.html").exists():
            raise ValueError("web/dist not found: run `npm run build` in web/ first")
        staged = ROOT / "infra" / ".build" / "site"
        shutil.rmtree(staged, ignore_errors=True)
        shutil.copytree(WEB_DIST, staged / "web")  # a layer's content lands in /opt
        web_fn = lambda_.Function(
            self,
            "Web",
            runtime=lambda_.Runtime.PYTHON_3_12,
            handler="handlers.web.handler",
            code=code,
            layers=[lambda_.LayerVersion(self, "SiteLayer", code=lambda_.Code.from_asset(str(staged)))],
            memory_size=512,
            timeout=cdk.Duration.seconds(10),
            log_group=logs.LogGroup(
                self,
                "WebLogs",
                retention=logs.RetentionDays.TWO_WEEKS,
                removal_policy=cdk.RemovalPolicy.DESTROY,
            ),
        )
        target = integrations.HttpLambdaIntegration("WebIntegration", web_fn)
        for path in ("/", "/{proxy+}"):
            http.add_routes(path=path, methods=[apigw.HttpMethod.GET], integration=target)
        cdk.CfnOutput(self, "AppUrl", value=http.api_endpoint)

    def _web(self, api_url: str) -> None:
        """The PWA on CloudFront (HTTPS is required for install + Share Target). Build web/ first."""
        if not (WEB_DIST / "index.html").exists():
            cdk.Annotations.of(self).add_warning(
                "web/dist not found: run `npm run build` in web/ to deploy the app"
            )
            return
        site = s3.Bucket(
            self,
            "Site",
            block_public_access=s3.BlockPublicAccess.BLOCK_ALL,
            enforce_ssl=True,
            removal_policy=cdk.RemovalPolicy.DESTROY,
            auto_delete_objects=True,
        )
        cdn = cloudfront.Distribution(
            self,
            "SiteCdn",
            default_root_object="index.html",
            default_behavior=cloudfront.BehaviorOptions(
                origin=origins.S3BucketOrigin.with_origin_access_control(site),
                viewer_protocol_policy=cloudfront.ViewerProtocolPolicy.REDIRECT_TO_HTTPS,
                cache_policy=cloudfront.CachePolicy.CACHING_OPTIMIZED,
            ),
            error_responses=[
                cloudfront.ErrorResponse(
                    http_status=403, response_http_status=200, response_page_path="/index.html"
                ),
                cloudfront.ErrorResponse(
                    http_status=404, response_http_status=200, response_page_path="/index.html"
                ),
            ],
        )
        s3deploy.BucketDeployment(
            self,
            "SiteFiles",
            destination_bucket=site,
            sources=[
                s3deploy.Source.asset(str(WEB_DIST)),
                s3deploy.Source.json_data("config.json", {"apiUrl": api_url}),
            ],
            # Small app: always revalidate so a new deploy (and sw.js) reaches phones right away.
            cache_control=[s3deploy.CacheControl.from_string("no-cache")],
            distribution=cdn,
            distribution_paths=["/*"],
            memory_limit=512,
        )
        cdk.CfnOutput(self, "AppUrl", value=f"https://{cdn.distribution_domain_name}")
