#!/usr/bin/env bash
# Run one command in the jobs task definition with a given image and wait for it. Used for migrations.
# usage: scripts/ecs-run.sh <name-prefix> <image> <command...>
set -euo pipefail
prefix=$1; image=$2; shift 2
cluster=$prefix
family=$prefix-jobs
subnets=$(aws ecs describe-services --cluster "$cluster" --services api --query 'services[0].networkConfiguration.awsvpcConfiguration.subnets' --output text | tr '\t' ',')
sgs=$(aws ecs describe-services --cluster "$cluster" --services api --query 'services[0].networkConfiguration.awsvpcConfiguration.securityGroups' --output text | tr '\t' ',')
td=$(aws ecs describe-task-definition --task-definition "$family" --query taskDefinition \
  | jq --arg img "$image" '.containerDefinitions[0].image=$img | del(.taskDefinitionArn,.revision,.status,.requiresAttributes,.compatibilities,.registeredAt,.registeredBy)')
arn=$(aws ecs register-task-definition --cli-input-json "$td" --query taskDefinition.taskDefinitionArn --output text)
overrides=$(jq -cn --args '{containerOverrides:[{name:"jobs",command:$ARGS.positional}]}' "$@")
task=$(aws ecs run-task --cluster "$cluster" --launch-type FARGATE --task-definition "$arn" \
  --network-configuration "awsvpcConfiguration={subnets=[$subnets],securityGroups=[$sgs]}" \
  --overrides "$overrides" --query 'tasks[0].taskArn' --output text)
aws ecs wait tasks-stopped --cluster "$cluster" --tasks "$task"
code=$(aws ecs describe-tasks --cluster "$cluster" --tasks "$task" --query 'tasks[0].containers[0].exitCode' --output text)
echo "exit code: $code"
exit "$code"
