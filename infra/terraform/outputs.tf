output "alb_dns_name" {
  value       = aws_lb.main.dns_name
  description = "Point api_domain and web_domain (CNAME/alias) here."
}
output "ecr_api" { value = aws_ecr_repository.api.repository_url }
output "ecr_web" { value = aws_ecr_repository.web.repository_url }
output "media_cdn" { value = local.media_cdn }
output "cluster" { value = aws_ecs_cluster.main.name }
output "jobs_task_definition" { value = aws_ecs_task_definition.jobs.family }
