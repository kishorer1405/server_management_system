import os
import logging
from datetime import datetime

logger = logging.getLogger(__name__)

class CloudWatchIntegration:
    """
    AWS CloudWatch Metrics Adapter.
    Supports live AWS CloudWatch metric retrieval when AWS credentials are present,
    or resilient simulated bridge mode when running in local development environments.
    """
    def __init__(self):
        self.enabled = os.getenv('CLOUDWATCH_ENABLED', '0') == '1'
        self.region = os.getenv('AWS_REGION', 'us-east-1')
        self.aws_access_key = os.getenv('AWS_ACCESS_KEY_ID')
        self.aws_secret_key = os.getenv('AWS_SECRET_ACCESS_KEY')

    def is_configured(self):
        return bool(self.enabled and self.aws_access_key and self.aws_secret_key)

    def fetch_metrics(self, instance_id, metric_name='CPUUtilization', start_time=None, end_time=None):
        """
        Retrieves timeseries metrics from AWS CloudWatch or provides realistic simulated points.
        """
        if not self.is_configured():
            logger.info(f"CloudWatch mock adapter active for instance '{instance_id}' ({metric_name}).")
            now = datetime.now()
            # Return realistic simulated CloudWatch data points
            return {
                'source': 'AWS-CloudWatch-Simulator',
                'instance_id': instance_id,
                'metric_name': metric_name,
                'region': self.region,
                'datapoints': [
                    {'timestamp': (now).strftime('%Y-%m-%d %H:%M:%S'), 'average': 48.2, 'unit': 'Percent'},
                    {'timestamp': (now).strftime('%Y-%m-%d %H:%M:%S'), 'average': 54.1, 'unit': 'Percent'},
                    {'timestamp': (now).strftime('%Y-%m-%d %H:%M:%S'), 'average': 62.8, 'unit': 'Percent'}
                ]
            }

        try:
            import boto3
            client = boto3.client(
                'cloudwatch',
                region_name=self.region,
                aws_access_key_id=self.aws_access_key,
                aws_secret_access_key=self.aws_secret_key
            )
            response = client.get_metric_statistics(
                Namespace='AWS/EC2',
                MetricName=metric_name,
                Dimensions=[{'Name': 'InstanceId', 'Value': instance_id}],
                StartTime=start_time or datetime.utcnow(),
                EndTime=end_time or datetime.utcnow(),
                Period=300,
                Statistics=['Average']
            )
            return {
                'source': 'AWS-CloudWatch-Live',
                'instance_id': instance_id,
                'metric_name': metric_name,
                'region': self.region,
                'datapoints': response.get('Datapoints', [])
            }
        except Exception as e:
            logger.warning(f"Failed to fetch CloudWatch metrics for {instance_id}: {e}")
            return {'source': 'error', 'error': str(e)}

    def map_to_pulseguard_payload(self, cloudwatch_metrics):
        """
        Maps CloudWatch data structure into the PulseGuard metrics ingestion format.
        """
        datapoints = cloudwatch_metrics.get('datapoints', [])
        avg_cpu = datapoints[0]['average'] if datapoints else 0.0
        return {
            'cpu_percent': avg_cpu,
            'source': cloudwatch_metrics.get('source'),
            'instance_id': cloudwatch_metrics.get('instance_id')
        }
