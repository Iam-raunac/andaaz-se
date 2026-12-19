"""Andaaz Se: the whole AWS stack in one CDK file.

  Browser (CloudFront + S3 static site, Cognito login)
     |  POST /recipes -> presigned S3 POST
     v
  S3 media bucket  --(EventBridge "Object Created" uploads/*)-->  Step Functions
     Init -> mark EXTRACTING -> Extract Lambda (ffmpeg: audio.flac + sharp frames)
          -> Parallel:
               Listen: Transcribe hi-IN job (start, poll) -> parse Lambda
               Watch:  Map (max 5 at a time) -> Nova 2 Lite frame batches (Bedrock Converse)
          -> Write: Strands Agent Lambda (Bedrock + Guardrail) -> verifier -> DynamoDB (REVIEW)
     on any error -> mark FAILED
  HTTP API (JWT authorizer) -> API Lambda: recipes, step corrections, approve, Polly, share
"""

from __future__ import annotations

from pathlib import Path

from aws_cdk import (
    CfnOutput,
    Duration,
    RemovalPolicy,
    Size,
    Stack,
)
from aws_cdk import aws_apigatewayv2 as apigw
from aws_cdk import aws_apigatewayv2_authorizers as authorizers
from aws_cdk import aws_apigatewayv2_integrations as integrations
from aws_cdk import aws_bedrock as bedrock
from aws_cdk import aws_cloudfront as cloudfront
from aws_cdk import aws_cloudfront_origins as origins
from aws_cdk import aws_cognito as cognito
from aws_cdk import aws_dynamodb as dynamodb
from aws_cdk import aws_events as events
from aws_cdk import aws_events_targets as targets
from aws_cdk import aws_iam as iam
from aws_cdk import aws_lambda as lambda_
from aws_cdk import aws_logs as logs
from aws_cdk import aws_s3 as s3
from aws_cdk import aws_s3_deployment as s3deploy
from aws_cdk import aws_stepfunctions as sfn
from aws_cdk import aws_stepfunctions_tasks as tasks
from constructs import Construct

ROOT = Path(__file__).resolve().parents[2]
BUILD = ROOT / "infra" / ".build"
FRONTEND_DIST = ROOT / "frontend" / "dist"


def _foundation_model(profile_or_model: str) -> str:
    """'us.amazon.nova-2-lite-v1:0' -> 'amazon.nova-2-lite-v1:0'."""
    for prefix in ("us.", "eu.", "jp.", "apac.", "global."):
        if profile_or_model.startswith(prefix):
            return profile_or_model[len(prefix):]
    return profile_or_model


class AndaazStack(Stack):
    def __init__(self, scope: Construct, construct_id: str, **kwargs) -> None:
        super().__init__(scope, construct_id, **kwargs)

        ctx = lambda k, d: self.node.try_get_context(k) if self.node.try_get_context(k) is not None else d  # noqa: E731
        vision_model = ctx("visionModelId", "us.amazon.nova-2-lite-v1:0")
        agent_model = ctx("agentModelId", "us.amazon.nova-2-lite-v1:0")
        transcribe_language = ctx("transcribeLanguage", "hi-IN")
        multi_language = str(ctx("identifyMultipleLanguages", "false")).lower() == "true"
        enable_guardrail = str(ctx("enableGuardrail", "true")).lower() == "true"
        frame_interval = str(ctx("frameIntervalSeconds", "2"))

        for bundle in ("core", "extract", "agent"):
            if not (BUILD / bundle / "handlers").exists():
                raise RuntimeError(f"Lambda bundle '{bundle}' missing. Run ./scripts/build_lambdas.sh first (see README).")

        # ------------------------------------------------------------------
        # Frontend hosting (private S3 + CloudFront with Origin Access Control)
        # ------------------------------------------------------------------
        site_bucket = s3.Bucket(
            self, "SiteBucket",
            block_public_access=s3.BlockPublicAccess.BLOCK_ALL,
            enforce_ssl=True,
            removal_policy=RemovalPolicy.DESTROY,
            auto_delete_objects=True,
        )
        distribution = cloudfront.Distribution(
            self, "Site",
            default_behavior=cloudfront.BehaviorOptions(
                origin=origins.S3BucketOrigin.with_origin_access_control(site_bucket),
                viewer_protocol_policy=cloudfront.ViewerProtocolPolicy.REDIRECT_TO_HTTPS,
                cache_policy=cloudfront.CachePolicy.CACHING_OPTIMIZED,
            ),
            default_root_object="index.html",
            error_responses=[
                cloudfront.ErrorResponse(http_status=403, response_http_status=200, response_page_path="/index.html", ttl=Duration.seconds(0)),
                cloudfront.ErrorResponse(http_status=404, response_http_status=200, response_page_path="/index.html", ttl=Duration.seconds(0)),
            ],
            comment="Andaaz Se web app",
        )
        site_url = f"https://{distribution.distribution_domain_name}"
        allowed_origins = [site_url, "http://localhost:5173"]

        # ------------------------------------------------------------------
        # Storage
        # ------------------------------------------------------------------
        media = s3.Bucket(
            self, "MediaBucket",
            block_public_access=s3.BlockPublicAccess.BLOCK_ALL,
            enforce_ssl=True,
            encryption=s3.BucketEncryption.S3_MANAGED,
            event_bridge_enabled=True,
            cors=[s3.CorsRule(
                allowed_methods=[s3.HttpMethods.POST, s3.HttpMethods.GET, s3.HttpMethods.HEAD],
                allowed_origins=allowed_origins,
                allowed_headers=["*"],
                max_age=3600,
            )],
            lifecycle_rules=[
                s3.LifecycleRule(prefix="tts/", expiration=Duration.days(30)),
                s3.LifecycleRule(abort_incomplete_multipart_upload_after=Duration.days(1)),
            ],
            removal_policy=RemovalPolicy.DESTROY,
            auto_delete_objects=True,
        )

        table = dynamodb.Table(
            self, "Recipes",
            partition_key=dynamodb.Attribute(name="recipeId", type=dynamodb.AttributeType.STRING),
            billing_mode=dynamodb.BillingMode.PAY_PER_REQUEST,
            point_in_time_recovery_specification=dynamodb.PointInTimeRecoverySpecification(point_in_time_recovery_enabled=True),
            removal_policy=RemovalPolicy.DESTROY,
        )
        table.add_global_secondary_index(
            index_name="byOwner",
            partition_key=dynamodb.Attribute(name="ownerId", type=dynamodb.AttributeType.STRING),
            sort_key=dynamodb.Attribute(name="createdAt", type=dynamodb.AttributeType.STRING),
        )
        table.add_global_secondary_index(
            index_name="byShareToken",
            partition_key=dynamodb.Attribute(name="shareToken", type=dynamodb.AttributeType.STRING),
        )

        # ------------------------------------------------------------------
        # Login
        # ------------------------------------------------------------------
        user_pool = cognito.UserPool(
            self, "Users",
            self_sign_up_enabled=True,
            sign_in_aliases=cognito.SignInAliases(email=True),
            auto_verify=cognito.AutoVerifiedAttrs(email=True),
            password_policy=cognito.PasswordPolicy(min_length=8, require_symbols=False),
            account_recovery=cognito.AccountRecovery.EMAIL_ONLY,
            removal_policy=RemovalPolicy.DESTROY,
        )
        user_pool_client = user_pool.add_client(
            "WebClient",
            auth_flows=cognito.AuthFlow(user_srp=True),
            generate_secret=False,
            prevent_user_existence_errors=True,
        )

        # ------------------------------------------------------------------
        # Bedrock Guardrail for the agent
        # ------------------------------------------------------------------
        guardrail_id = guardrail_version = None
        guardrail_arn = None
        if enable_guardrail:
            filters = [
                bedrock.CfnGuardrail.ContentFilterConfigProperty(type=t, input_strength=s, output_strength=s)
                for t, s in (("HATE", "HIGH"), ("INSULTS", "MEDIUM"), ("SEXUAL", "HIGH"), ("MISCONDUCT", "MEDIUM"), ("VIOLENCE", "LOW"))
            ]
            guardrail = bedrock.CfnGuardrail(
                self, "AgentGuardrail",
                name=f"{construct_id}-agent",
                description="Keeps the recipe agent on safe, family-friendly cooking content",
                blocked_input_messaging="Is video ka content process nahi ho sakta.",
                blocked_outputs_messaging="Recipe mein kuch aisa tha jo hum nahi likh sakte.",
                content_policy_config=bedrock.CfnGuardrail.ContentPolicyConfigProperty(filters_config=filters),
                word_policy_config=bedrock.CfnGuardrail.WordPolicyConfigProperty(
                    managed_word_lists_config=[bedrock.CfnGuardrail.ManagedWordsConfigProperty(type="PROFANITY")]
                ),
                sensitive_information_policy_config=bedrock.CfnGuardrail.SensitiveInformationPolicyConfigProperty(
                    pii_entities_config=[
                        bedrock.CfnGuardrail.PiiEntityConfigProperty(type="PHONE", action="ANONYMIZE"),
                        bedrock.CfnGuardrail.PiiEntityConfigProperty(type="EMAIL", action="ANONYMIZE"),
                    ]
                ),
            )
            version = bedrock.CfnGuardrailVersion(self, "AgentGuardrailVersion", guardrail_identifier=guardrail.attr_guardrail_id)
            guardrail_id = guardrail.attr_guardrail_id
            guardrail_version = version.attr_version
            guardrail_arn = guardrail.attr_guardrail_arn

        # ------------------------------------------------------------------
        # Lambdas
        # ------------------------------------------------------------------
        common_env = {
            "MEDIA_BUCKET": media.bucket_name,
            "RECIPES_TABLE": table.table_name,
            "VISION_MODEL_ID": vision_model,
            "AGENT_MODEL_ID": agent_model,
            "FRAME_INTERVAL_SECONDS": frame_interval,
            "POWERTOOLS_SERVICE_NAME": "andaaz-se",
        }
        if guardrail_id:
            common_env["GUARDRAIL_ID"] = guardrail_id
            common_env["GUARDRAIL_VERSION"] = guardrail_version

        def fn(name: str, bundle: str, handler: str, memory: int, timeout_s: int, **extra) -> lambda_.Function:
            log_group = logs.LogGroup(self, f"{name}Logs", retention=logs.RetentionDays.ONE_MONTH, removal_policy=RemovalPolicy.DESTROY)
            f = lambda_.Function(
                self, name,
                runtime=lambda_.Runtime.PYTHON_3_12,
                architecture=lambda_.Architecture.X86_64,
                code=lambda_.Code.from_asset(str(BUILD / bundle)),
                handler=handler,
                memory_size=memory,
                timeout=Duration.seconds(timeout_s),
                environment=dict(common_env),
                tracing=lambda_.Tracing.ACTIVE,
                log_group=log_group,
                **extra,
            )
            table.grant_read_write_data(f)
            return f

        extract_fn = fn("ExtractFn", "extract", "handlers.extract.handler", 3008, 600,
                        ephemeral_storage_size=Size.gibibytes(4))
        media.grant_read_write(extract_fn)

        parse_fn = fn("ParseTranscriptFn", "core", "handlers.parse_transcript.handler", 512, 60)
        media.grant_read_write(parse_fn)

        vision_fn = fn("VisionFn", "core", "handlers.vision_batch.handler", 1024, 300)
        media.grant_read_write(vision_fn)

        agent_fn = fn("AgentFn", "agent", "handlers.agent.handler", 2048, 900)
        media.grant_read_write(agent_fn)

        api_fn = fn("ApiFn", "core", "handlers.api.handler", 512, 29)
        media.grant_read_write(api_fn)
        api_fn.add_to_role_policy(iam.PolicyStatement(actions=["polly:SynthesizeSpeech"], resources=["*"]))

        def bedrock_access(f: lambda_.Function, model: str) -> None:
            foundation = _foundation_model(model)
            resources = [f"arn:aws:bedrock:*::foundation-model/{foundation}"]
            if model != foundation:
                resources.append(f"arn:aws:bedrock:{self.region}:{self.account}:inference-profile/{model}")
            f.add_to_role_policy(iam.PolicyStatement(
                actions=["bedrock:InvokeModel", "bedrock:InvokeModelWithResponseStream"], resources=resources,
            ))

        bedrock_access(vision_fn, vision_model)
        bedrock_access(agent_fn, agent_model)
        if guardrail_arn:
            agent_fn.add_to_role_policy(iam.PolicyStatement(actions=["bedrock:ApplyGuardrail"], resources=[guardrail_arn]))

        # ------------------------------------------------------------------
        # Step Functions pipeline
        # ------------------------------------------------------------------
        def ddb_set(id_: str, expression: str, values: dict[str, tasks.DynamoAttributeValue], names: dict[str, str] | None = None) -> tasks.DynamoUpdateItem:
            return tasks.DynamoUpdateItem(
                self, id_,
                table=table,
                key={"recipeId": tasks.DynamoAttributeValue.from_string(sfn.JsonPath.string_at("$.recipeId"))},
                update_expression=expression,
                expression_attribute_names=names,
                expression_attribute_values=values,
                result_path=sfn.JsonPath.DISCARD,
            )

        s = tasks.DynamoAttributeValue.from_string
        now = sfn.JsonPath.string_at("$$.State.EnteredTime")

        init = sfn.Pass(
            self, "Init",
            parameters={
                "bucket.$": "$.detail.bucket.name",
                "key.$": "$.detail.object.key",
                "ownerId.$": "States.ArrayGetItem(States.StringSplit($.detail.object.key, '/'), 1)",
                "recipeId.$": "States.ArrayGetItem(States.StringSplit($.detail.object.key, '/'), 2)",
            },
        )

        mark_extracting = ddb_set(
            "MarkExtracting",
            "SET #s = :s, ownerId = if_not_exists(ownerId, :o), videoKey = :k, executionArn = :e, "
            "updatedAt = :u, createdAt = if_not_exists(createdAt, :u), #v = if_not_exists(#v, :zero) "
            "REMOVE #err, recipeJson, listenStatus, watchStatus",
            {
                ":s": s("EXTRACTING"),
                ":o": s(sfn.JsonPath.string_at("$.ownerId")),
                ":k": s(sfn.JsonPath.string_at("$.key")),
                ":e": s(sfn.JsonPath.string_at("$$.Execution.Id")),
                ":u": s(now),
                ":zero": tasks.DynamoAttributeValue.from_number(0),
            },
            {"#s": "status", "#err": "error", "#v": "version"},
        )

        extract = tasks.LambdaInvoke(
            self, "Extract audio and frames",
            lambda_function=extract_fn,
            payload=sfn.TaskInput.from_object({
                "bucket": sfn.JsonPath.string_at("$.bucket"),
                "key": sfn.JsonPath.string_at("$.key"),
                "recipeId": sfn.JsonPath.string_at("$.recipeId"),
            }),
            payload_response_only=True,
            result_path="$.extract",
        )

        # --- Listen (Amazon Transcribe) ---
        transcribe_params: dict = {
            "TranscriptionJobName": sfn.JsonPath.format("andaaz-{}-{}", sfn.JsonPath.string_at("$.recipeId"), sfn.JsonPath.string_at("$$.Execution.Name")),
            "Media": {"MediaFileUri": sfn.JsonPath.string_at("$.extract.audioUri")},
            "MediaFormat": "flac",
            "OutputBucketName": media.bucket_name,
            "OutputKey": sfn.JsonPath.format("work/{}/transcribe.json", sfn.JsonPath.string_at("$.recipeId")),
        }
        if multi_language:
            transcribe_params.update({"IdentifyMultipleLanguages": True, "LanguageOptions": ["hi-IN", "en-IN"]})
        else:
            transcribe_params["LanguageCode"] = transcribe_language

        start_transcribe = tasks.CallAwsService(
            self, "Start Transcribe hi-IN",
            service="transcribe",
            action="startTranscriptionJob",
            iam_action="transcribe:StartTranscriptionJob",
            iam_resources=["*"],
            parameters=transcribe_params,
            result_path="$.transcribe",
        )
        wait_transcribe = sfn.Wait(self, "Wait for Transcribe", time=sfn.WaitTime.duration(Duration.seconds(8)))
        get_transcribe = tasks.CallAwsService(
            self, "Get Transcribe status",
            service="transcribe",
            action="getTranscriptionJob",
            iam_action="transcribe:GetTranscriptionJob",
            iam_resources=["*"],
            parameters={"TranscriptionJobName": sfn.JsonPath.string_at("$.transcribe.TranscriptionJob.TranscriptionJobName")},
            result_path="$.transcribe",
        )
        parse_transcript = tasks.LambdaInvoke(
            self, "Parse transcript",
            lambda_function=parse_fn,
            payload=sfn.TaskInput.from_object({
                "recipeId": sfn.JsonPath.string_at("$.recipeId"),
                "bucket": sfn.JsonPath.string_at("$.bucket"),
                "hasAudio": True,
                "languageCode": transcribe_language,
            }),
            payload_response_only=True,
            result_path="$.listen",
        )
        no_audio = tasks.LambdaInvoke(
            self, "No audio: empty transcript",
            lambda_function=parse_fn,
            payload=sfn.TaskInput.from_object({
                "recipeId": sfn.JsonPath.string_at("$.recipeId"),
                "bucket": sfn.JsonPath.string_at("$.bucket"),
                "hasAudio": False,
            }),
            payload_response_only=True,
            result_path="$.listen",
        )
        listen_done = ddb_set("Mark listen done", "SET listenStatus = :d", {":d": s("DONE")})
        transcribe_failed = sfn.Fail(self, "Transcribe failed", error="TranscribeFailed",
                                     cause="Amazon Transcribe job failed (check the job in the Transcribe console)")

        listen_branch = sfn.Choice(self, "Has audio?").when(
            sfn.Condition.boolean_equals("$.extract.hasAudio", True),
            start_transcribe.next(wait_transcribe).next(get_transcribe).next(
                sfn.Choice(self, "Transcribe done?")
                .when(sfn.Condition.string_equals("$.transcribe.TranscriptionJob.TranscriptionJobStatus", "COMPLETED"),
                      parse_transcript.next(listen_done))
                .when(sfn.Condition.string_equals("$.transcribe.TranscriptionJob.TranscriptionJobStatus", "FAILED"), transcribe_failed)
                .otherwise(wait_transcribe)
            ),
        ).otherwise(no_audio.next(listen_done))

        # --- Watch (Nova 2 Lite on Bedrock) ---
        describe_batch = tasks.LambdaInvoke(
            self, "Nova 2 Lite: describe frames",
            lambda_function=vision_fn,
            payload_response_only=True,
        )
        describe_batch.add_retry(
            errors=["BedrockThrottled", "Lambda.TooManyRequestsException"],
            interval=Duration.seconds(5), backoff_rate=2.0, max_attempts=5,
        )
        watch_map = sfn.Map(
            self, "Watch frames (Map)",
            items_path="$.extract.batches",
            max_concurrency=5,  # new accounts have low Lambda + Bedrock limits
            result_path="$.vision",
        )
        watch_map.item_processor(describe_batch)
        watch_done = ddb_set("Mark watch done", "SET watchStatus = :d", {":d": s("DONE")})
        watch_branch = watch_map.next(watch_done)

        analyse = sfn.Parallel(
            self, "Listen and Watch",
            result_path="$.analysis",
            result_selector={
                "transcriptKey.$": "$[0].listen.transcriptKey",
                "language.$": "$[0].listen.language",
                "vision.$": "$[1].vision",
            },
        ).branch(listen_branch).branch(watch_branch)

        # --- Write (Strands Agent) ---
        write = tasks.LambdaInvoke(
            self, "Strands Agent: write recipe",
            lambda_function=agent_fn,
            payload=sfn.TaskInput.from_object({
                "recipeId": sfn.JsonPath.string_at("$.recipeId"),
                "bucket": sfn.JsonPath.string_at("$.bucket"),
                "transcriptKey": sfn.JsonPath.string_at("$.analysis.transcriptKey"),
                "vision": sfn.JsonPath.list_at("$.analysis.vision"),
                "visionModelId": vision_model,
            }),
            payload_response_only=True,
            result_path="$.agent",
        )
        write.add_retry(errors=["Lambda.TooManyRequestsException"], interval=Duration.seconds(10), max_attempts=3)

        pipeline = sfn.Parallel(self, "Pipeline", result_path=sfn.JsonPath.DISCARD).branch(
            mark_extracting.next(extract).next(analyse).next(write)
        )
        mark_failed = ddb_set(
            "Mark FAILED",
            "SET #s = :s, #err = :c, errorType = :e, updatedAt = :u",
            {
                ":s": s("FAILED"),
                ":c": s(sfn.JsonPath.string_at("$.failure.Cause")),
                ":e": s(sfn.JsonPath.string_at("$.failure.Error")),
                ":u": s(now),
            },
            {"#s": "status", "#err": "error"},
        )
        pipeline.add_catch(mark_failed.next(sfn.Fail(self, "Failed", error="PipelineFailed")), result_path="$.failure")

        sm_logs = logs.LogGroup(self, "PipelineLogs", retention=logs.RetentionDays.ONE_MONTH, removal_policy=RemovalPolicy.DESTROY)
        state_machine = sfn.StateMachine(
            self, "Pipeline StateMachine",
            state_machine_name=f"{construct_id}-pipeline",
            definition_body=sfn.DefinitionBody.from_chainable(init.next(pipeline).next(sfn.Succeed(self, "Recipe ready for review"))),
            timeout=Duration.minutes(40),
            tracing_enabled=True,
            logs=sfn.LogOptions(destination=sm_logs, level=sfn.LogLevel.ERROR),
        )
        # Transcribe reads the audio and writes its JSON with the caller's (the state machine's) permissions
        media.grant_read_write(state_machine)

        events.Rule(
            self, "OnVideoUploaded",
            event_pattern=events.EventPattern(
                source=["aws.s3"],
                detail_type=["Object Created"],
                detail={"bucket": {"name": [media.bucket_name]}, "object": {"key": [{"prefix": "uploads/"}]}},
            ),
            targets=[targets.SfnStateMachine(state_machine)],
        )

        # ------------------------------------------------------------------
        # HTTP API
        # ------------------------------------------------------------------
        jwt = authorizers.HttpJwtAuthorizer(
            "CognitoJwt",
            jwt_issuer=f"https://cognito-idp.{self.region}.amazonaws.com/{user_pool.user_pool_id}",
            jwt_audience=[user_pool_client.user_pool_client_id],
        )
        http_api = apigw.HttpApi(
            self, "Api",
            cors_preflight=apigw.CorsPreflightOptions(
                allow_origins=allowed_origins,
                allow_methods=[apigw.CorsHttpMethod.GET, apigw.CorsHttpMethod.POST, apigw.CorsHttpMethod.PATCH, apigw.CorsHttpMethod.DELETE, apigw.CorsHttpMethod.OPTIONS],
                allow_headers=["authorization", "content-type"],
                max_age=Duration.hours(1),
            ),
        )
        stage = http_api.default_stage.node.default_child  # type: ignore[union-attr]
        stage.default_route_settings = apigw.CfnStage.RouteSettingsProperty(throttling_burst_limit=40, throttling_rate_limit=20)  # type: ignore[attr-defined]

        api_integration = integrations.HttpLambdaIntegration("ApiIntegration", api_fn)
        private_routes = [
            ("/recipes", [apigw.HttpMethod.GET, apigw.HttpMethod.POST]),
            ("/recipes/{id}", [apigw.HttpMethod.GET, apigw.HttpMethod.DELETE]),
            ("/recipes/{id}/trace", [apigw.HttpMethod.GET]),
            ("/recipes/{id}/steps/{index}", [apigw.HttpMethod.PATCH]),
            ("/recipes/{id}/approve", [apigw.HttpMethod.POST]),
            ("/recipes/{id}/speak", [apigw.HttpMethod.POST]),
            ("/recipes/{id}/share", [apigw.HttpMethod.POST]),
        ]
        for path, methods in private_routes:
            http_api.add_routes(path=path, methods=methods, integration=api_integration, authorizer=jwt)
        for path, methods in [
            ("/shared/{token}", [apigw.HttpMethod.GET]),
            ("/shared/{token}/speak", [apigw.HttpMethod.POST]),
            ("/rules", [apigw.HttpMethod.GET]),
        ]:
            http_api.add_routes(path=path, methods=methods, integration=api_integration)

        # ------------------------------------------------------------------
        # Deploy the built frontend + a runtime config.json
        # ------------------------------------------------------------------
        sources = [s3deploy.Source.json_data("config.json", {
            "region": self.region,
            "apiUrl": http_api.api_endpoint,
            "userPoolId": user_pool.user_pool_id,
            "userPoolClientId": user_pool_client.user_pool_client_id,
            "stateMachineArn": state_machine.state_machine_arn,
        })]
        if (FRONTEND_DIST / "index.html").exists():
            sources.insert(0, s3deploy.Source.asset(str(FRONTEND_DIST)))
        s3deploy.BucketDeployment(
            self, "DeploySite",
            sources=sources,
            destination_bucket=site_bucket,
            distribution=distribution,
            distribution_paths=["/*"],
            memory_limit=512,
        )

        CfnOutput(self, "SiteUrl", value=site_url)
        CfnOutput(self, "ApiUrl", value=http_api.api_endpoint)
        CfnOutput(self, "UserPoolId", value=user_pool.user_pool_id)
        CfnOutput(self, "UserPoolClientId", value=user_pool_client.user_pool_client_id)
        CfnOutput(self, "MediaBucketName", value=media.bucket_name)
        CfnOutput(self, "RecipesTableName", value=table.table_name)
        CfnOutput(self, "StateMachineArn", value=state_machine.state_machine_arn)
        if guardrail_id:
            CfnOutput(self, "GuardrailId", value=guardrail_id)
