import json
import traceback
import time

from logzero import logger

from app.aws_factory import get_aws_resource, get_aws_client
from app.pdf_processor import PDFProcessor, generate_guid
from app.settings import INCOMING_QUEUE, PRIORITY_QUEUE, MONITOR_SLEEP_SECS, COMPLETED_TOPIC_ARN
from app.signal_handler import SignalHandler

sqs = get_aws_resource("sqs")
sns = get_aws_client("sns")


def start_monitoring():
    incoming_queue = sqs.get_queue_by_name(QueueName=INCOMING_QUEUE)
    priority_queue = sqs.get_queue_by_name(QueueName=PRIORITY_QUEUE) if PRIORITY_QUEUE else None

    if priority_queue:
        logger.info(
            f"starting monitoring with priority queue '{PRIORITY_QUEUE}' "
            f"and standard queue '{INCOMING_QUEUE}'"
        )
    else:
        logger.info(f"starting monitoring queue '{INCOMING_QUEUE}'")

    signal_handler = SignalHandler()

    try:
        if priority_queue:
            _run_priority_loop(priority_queue, incoming_queue, signal_handler)
        else:
            _run_standard_loop(incoming_queue, signal_handler)
    except Exception as e:
        logger.error(f"Error getting messages: {e}")
        raise e

    logger.info("stopped monitoring...")


def _run_standard_loop(incoming_queue, signal_handler):
    """Original polling behaviour — unchanged."""
    while not signal_handler.cancellation_requested():
        message_received = False
        for message in incoming_queue.receive_messages(WaitTimeSeconds=20, MaxNumberOfMessages=10):
            if message and not signal_handler.cancellation_requested():
                message_received = True
                try:
                    if _handle_message(message):
                        message.delete()
                except Exception:
                    e = traceback.format_exc()
                    logger.error(f"Error processing message: {e}")
                else:
                    message_received = False

        if not message_received and not signal_handler.cancellation_requested():
            time.sleep(MONITOR_SLEEP_SECS)


def _run_priority_loop(priority_queue, standard_queue, signal_handler):
    """Priority-first polling. Drains the priority queue before touching the standard queue.

    Uses WaitTimeSeconds=2 on the standard queue so a new priority item is visible
    within ~2 seconds rather than waiting up to 20 seconds.
    MaxNumberOfMessages=1 throughout so the priority queue is re-checked after every job.
    """
    while not signal_handler.cancellation_requested():
        # Non-blocking check of priority queue first.
        priority_messages = priority_queue.receive_messages(
            WaitTimeSeconds=0, MaxNumberOfMessages=1
        )
        if priority_messages:
            logger.info("Processing message from priority queue")
            _process_single_message(priority_messages[0])
            continue  # Re-check priority queue before touching standard queue.

        if signal_handler.cancellation_requested():
            break

        # Priority queue empty — short-poll the standard queue.
        # WaitTimeSeconds=2 keeps priority latency to ~2 seconds vs up to 20 with a full long-poll.
        standard_messages = standard_queue.receive_messages(
            WaitTimeSeconds=2, MaxNumberOfMessages=1
        )
        if standard_messages:
            logger.info("Processing message from standard queue")
            _process_single_message(standard_messages[0])
        # No explicit sleep: WaitTimeSeconds=2 provides back-off when both queues are idle.


def _process_single_message(message):
    try:
        if _handle_message(message):
            message.delete()
    except Exception:
        logger.error(f"Error processing message: {traceback.format_exc()}")


def _handle_message(received_message):
    message = json.loads(received_message.body)
    message_body = json.loads(message["Message"])
    pdf_location = message_body.get("pdfLocation", "")
    if not pdf_location:
        logger.error("Message does not specify pdf location")
        return False

    output = message_body.get("outputLocation", "")
    if not output:
        logger.error("Message does not specify output location")
        return False

    pdf_identifier = message_body.get("pdfIdentifier", generate_guid())

    processor = PDFProcessor(pdf_location, pdf_identifier, output)
    success = processor.extract_alto()

    if success:
        logger.info(f"Processing {pdf_location} finished successfully")
        _raise_completed_notification(message_body, len(processor.generated_alto))
    else:
        logger.info(f"Processing {pdf_location} failed")

    return success


def _raise_completed_notification(original_message, number_of_altos):
    if not COMPLETED_TOPIC_ARN:
        logger.info("No topic ARN configured.")
        return

    try:
        original_message["numberOfFiles"] = number_of_altos
        response = sns.publish(
            TopicArn=COMPLETED_TOPIC_ARN, Message=json.dumps(original_message)
        )
    except Exception as e:
        logger.error(f"Error raising completed notification. {e}")


if __name__ == "__main__":
    start_monitoring()
