#!/usr/bin/env python3
import os

import aws_cdk as cdk

from andaaz_infra.stack import AndaazStack

app = cdk.App()
AndaazStack(
    app,
    "AndaazSe",
    env=cdk.Environment(
        account=os.environ.get("CDK_DEFAULT_ACCOUNT"),
        # us-east-1: Nova 2 Lite (US cross-region profile), Transcribe hi-IN, Polly Kajal, Strands all work here
        region=os.environ.get("CDK_DEFAULT_REGION", "us-east-1"),
    ),
    description="Andaaz Se: dadi ke cooking video se step-by-step recipe (Transcribe + Nova 2 Lite + Strands Agent)",
)
cdk.Tags.of(app).add("project", "andaaz-se")
app.synth()
