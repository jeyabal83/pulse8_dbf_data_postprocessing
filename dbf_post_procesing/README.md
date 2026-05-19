
# DBF ECS Production Pipeline

## Build Docker

docker build -t dbf-pipeline .

## Run Local

docker run -it --rm \
-v /prim-dev-p8-dbf-01:/prim-dev-p8-dbf-01 \
dbf-pipeline

## ECS Deployment

Register ecs-task-definition.json in ECS.

## Output

Final IBP file:
    /prim-dev-p8-dbf-01/outbound
