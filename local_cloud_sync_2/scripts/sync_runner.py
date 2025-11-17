#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import requests
import json
from xmlrpc import client
from datetime import datetime
import logging
from odoo import _

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class OdooSync:
    """Handles synchronization between Odoo instances"""

    def __init__(self, server_url, db_name, username, password, raise_exceptions=False):
        """
        Initialize Odoo synchronization client

        Args:
            server_url (str): Base URL of Odoo server (e.g., 'https://odoo.example.com')
            db_name (str): Name of the database
            username (str): API username
            password (str): API password
            raise_exceptions (bool): Whether to raise exceptions or return False on errors
        """
        self.server_url = server_url.rstrip('/')
        self.db_name = db_name
        self.username = username
        self.password = password
        self.raise_exceptions = raise_exceptions
        self.uid = None
        self.models = None
        self.session_id = None

        # Initialize connections
        self._setup_connections()

    def _setup_connections(self):
        """Setup both XML-RPC and JSON-RPC connections"""
        self._setup_xmlrpc()
        self._setup_jsonrpc()

    def _setup_xmlrpc(self):
        """Initialize XML-RPC connection"""
        try:
            common = client.ServerProxy(f'{self.server_url}/xmlrpc/2/common')
            self.uid = common.authenticate(self.db_name, self.username, self.password, {})
            self.models = client.ServerProxy(f'{self.server_url}/xmlrpc/2/object')
            logger.info("XML-RPC connection established successfully")
            return True
        except Exception as e:
            error_msg = _("Failed to establish XML-RPC connection: %s") % str(e)
            logger.error(error_msg)
            if self.raise_exceptions:
                raise ConnectionError(error_msg)
            return False

    def _setup_jsonrpc(self):
        """Initialize JSON-RPC session"""
        try:
            auth_url = f"{self.server_url}/web/session/authenticate"
            headers = {'Content-type': 'application/json'}
            data = {
                "jsonrpc": "2.0",
                "params": {
                    "db": self.db_name,
                    "login": self.username,
                    "password": self.password,
                },
            }
            response = requests.post(auth_url, json=data, headers=headers)

            if response.status_code == 200 and response.json().get('result'):
                self.session_id = response.cookies.get('session_id')
                logger.info("JSON-RPC session established successfully")
                return True

            error_msg = _("Authentication failed: %s") % response.text
            logger.error(error_msg)
            if self.raise_exceptions:
                raise ConnectionError(error_msg)
            return False

        except Exception as e:
            error_msg = _("Failed to establish JSON-RPC session: %s") % str(e)
            logger.error(error_msg)
            if self.raise_exceptions:
                raise ConnectionError(error_msg)
            return False

    def _execute_xmlrpc(self, model, method, *args, **kwargs):
        """
        Execute XML-RPC call with error handling

        Args:
            model (str): Target model name
            method (str): Method to call
            *args: Positional arguments
            **kwargs: Keyword arguments

        Returns:
            Result of the operation or False if failed
        """
        try:
            return self.models.execute_kw(
                self.db_name, self.uid, self.password,
                model, method, *args, **kwargs
            )
        except Exception as e:
            error_msg = _("XML-RPC %s.%s failed: %s") % (model, method, str(e))
            logger.error(error_msg)
            if self.raise_exceptions:
                raise Exception(error_msg)
            return False

    def _execute_jsonrpc(self, model, method, args=None, kwargs=None):
        """
        Execute JSON-RPC call with error handling

        Args:
            model (str): Target model name
            method (str): Method to call
            args (list): Positional arguments
            kwargs (dict): Keyword arguments

        Returns:
            Result of the operation or False if failed
        """
        try:
            url = f"{self.server_url}/web/dataset/call_kw/{model}/{method}"
            headers = {
                'Content-type': 'application/json',
                'Cookie': f'session_id={self.session_id}'
            }
            payload = {
                "jsonrpc": "2.0",
                "method": "call",
                "params": {
                    "model": model,
                    "method": method,
                    "args": args or [],
                    "kwargs": kwargs or {},
                },
            }
            response = requests.post(url, json=payload, headers=headers)

            if response.status_code == 200:
                result = response.json()
                if result.get('error'):
                    error_msg = _("JSON-RPC %s.%s error: %s") % (model, method, result['error'])
                    logger.error(error_msg)
                    if self.raise_exceptions:
                        raise Exception(error_msg)
                    return False
                return result.get('result', False)

            error_msg = _("JSON-RPC %s.%s failed with status %s: %s") % (
                model, method, response.status_code, response.text)
            logger.error(error_msg)
            if self.raise_exceptions:
                raise Exception(error_msg)
            return False

        except Exception as e:
            error_msg = _("JSON-RPC %s.%s exception: %s") % (model, method, str(e))
            logger.error(error_msg)
            if self.raise_exceptions:
                raise Exception(error_msg)
            return False

    def create_record(self, model, values):
        """
        Create a new record in Odoo

        Args:
            model (str): Target model name
            values (dict): Field values for the new record

        Returns:
            int: ID of created record or False if failed
        """
        # Try XML-RPC first
        result = self._execute_xmlrpc(model, 'create', [values])
        if result is not False:
            return result

        # Fallback to JSON-RPC
        return self._execute_jsonrpc(model, 'create', args=[values])

    def update_record(self, model, record_id, values):
        """
        Update an existing record

        Args:
            model (str): Target model name
            record_id (int): ID of record to update
            values (dict): Field values to update

        Returns:
            bool: True if successful, False otherwise
        """
        # Try XML-RPC first
        result = self._execute_xmlrpc(model, 'write', [[record_id], values])
        if result is not False:
            return result

        # Fallback to JSON-RPC
        return self._execute_jsonrpc(model, 'write', args=[[record_id], values])

    def search_record(self, model, domain, limit=1, fields=None):
        """
        Search for records

        Args:
            model (str): Target model name
            domain (list): Search domain
            limit (int): Maximum number of records to return
            fields (list): Fields to return

        Returns:
            list: List of record IDs or dictionaries (if fields specified)
        """
        kwargs = {'limit': limit}
        if fields:
            kwargs['fields'] = fields

        # Try XML-RPC first
        result = self._execute_xmlrpc(model, 'search_read' if fields else 'search', [domain], kwargs)
        if result is not False:
            return result

        # Fallback to JSON-RPC
        return self._execute_jsonrpc(model, 'search_read' if fields else 'search', args=[domain], kwargs=kwargs) or []

    def read_record(self, model, record_id, fields=None):
        """
        Read record data

        Args:
            model (str): Target model name
            record_id (int): ID of record to read
            fields (list): Specific fields to read (None for all fields)

        Returns:
            dict: Dictionary of field values or empty dict if failed
        """
        kwargs = {'fields': fields} if fields else {}

        # Try XML-RPC first
        result = self._execute_xmlrpc(model, 'read', [[record_id]], kwargs)
        if result is not False and result:
            return result[0]

        # Fallback to JSON-RPC
        return self._execute_jsonrpc(model, 'read', args=[[record_id]], kwargs=kwargs) or {}

    def delete_record(self, model, record_id):
        """
        Delete a record

        Args:
            model (str): Target model name
            record_id (int): ID of record to delete

        Returns:
            bool: True if successful, False otherwise
        """
        # Try XML-RPC first
        result = self._execute_xmlrpc(model, 'unlink', [[record_id]])
        if result is not False:
            return result

        # Fallback to JSON-RPC
        return self._execute_jsonrpc(model, 'unlink', args=[[record_id]])

    # Specialized Methods for Sale Orders
    def create_sale_order(self, order_data):
        """
        Create a sale order with proper line handling

        Args:
            order_data (dict): Dictionary containing:
                - partner_id (required)
                - order_line (list of line dictionaries)
                - other sale.order fields

        Returns:
            int: ID of created order or False if failed
        """
        try:
            # Prepare base order data without lines
            base_data = {k: v for k, v in order_data.items() if k != 'order_line'}

            # Create order first
            order_id = self.create_record('sale.order', base_data)
            if not order_id:
                raise Exception(_("Failed to create sale order"))

            # Add order lines if specified
            if 'order_line' in order_data:
                for line in order_data['order_line']:
                    line['order_id'] = order_id
                    line_id = self.create_record('sale.order.line', line)
                    if not line_id:
                        logger.warning(_("Failed to create order line for order %s"), order_id)

            logger.info(_("Successfully created sale order %s"), order_id)
            return order_id

        except Exception as e:
            error_msg = _("Sale order creation failed: %s") % str(e)
            logger.error(error_msg)
            if self.raise_exceptions:
                raise Exception(error_msg)
            return False

    def update_sale_order(self, order_id, update_data):
        """
        Update a sale order

        Args:
            order_id (int): ID of order to update
            update_data (dict): Dictionary of fields to update
                May include 'order_line' for line updates

        Returns:
            bool: True if successful, False otherwise
        """
        try:
            # Handle order line updates separately
            line_updates = update_data.pop('order_line', None)

            # Update main order fields
            if update_data:
                if not self.update_record('sale.order', order_id, update_data):
                    raise Exception(_("Failed to update order fields"))

            # Process line updates if specified
            if line_updates:
                for line_update in line_updates:
                    if 'id' in line_update:  # Existing line
                        line_id = line_update.pop('id')
                        if not self.update_record('sale.order.line', line_id, line_update):
                            logger.warning(_("Failed to update line %s for order %s"), line_id, order_id)
                    else:  # New line
                        line_update['order_id'] = order_id
                        if not self.create_record('sale.order.line', line_update):
                            logger.warning(_("Failed to create new line for order %s"), order_id)

            logger.info(_("Successfully updated sale order %s"), order_id)
            return True

        except Exception as e:
            error_msg = _("Sale order update failed: %s") % str(e)
            logger.error(error_msg)
            if self.raise_exceptions:
                raise Exception(error_msg)
            return False

    def find_sale_order(self, external_reference, fields=None):
        """
        Find sale order by external reference

        Args:
            external_reference (str): client_order_ref value
            fields (list): Specific fields to return (None for just ID)

        Returns:
            dict/int: Order data (if fields specified) or ID, None if not found
        """
        try:
            domain = [('client_order_ref', '=', external_reference)]

            if fields:
                orders = self.search_record('sale.order', domain, fields=fields)
                return orders[0] if orders else None
            else:
                order_ids = self.search_record('sale.order', domain)
                return order_ids[0] if order_ids else None

        except Exception as e:
            error_msg = _("Sale order search failed: %s") % str(e)
            logger.error(error_msg)
            if self.raise_exceptions:
                raise Exception(error_msg)
            return None

    # Sync Log Specific Methods
    def update_sync_log(self, log_id, status, error_message=None):
        """
        Update sync log status

        Args:
            log_id (int): ID of sync.log record
            status (str): New status ('pending', 'completed', 'failed')
            error_message (str): Optional error message

        Returns:
            bool: True if successful, False otherwise
        """
        update_data = {
            'status': status,
            'sync_date': datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        }
        if error_message:
            update_data['error_message'] = str(error_message)[:500]  # Limit length

        return self.update_record('sync.log', log_id, update_data)

    def create_sync_log(self, model_name, operation, payload, reference=None, status='pending'):
        """
        Create a new sync log record

        Args:
            model_name (str): Target model name
            operation (str): Operation type ('create', 'update', 'delete')
            payload (dict): Data payload for the operation
            reference (str): Optional reference identifier
            status (str): Initial status (default: 'pending')

        Returns:
            int: ID of created log record or False if failed
        """
        log_data = {
            'name': reference or f"SYNC-{datetime.now().strftime('%Y%m%d-%H%M%S')}",
            'model_name': model_name,
            'operation': operation,
            'status': status,
            'data_payload': str(payload),
        }
        return self.create_record('sync.log', log_data)

    # Batch Operations
    def execute_in_batches(self, model, method, data_list, batch_size=50):
        """
        Execute operations in batches

        Args:
            model (str): Target model name
            method (str): Method to call ('create', 'write', 'unlink')
            data_list (list): List of data dictionaries or IDs
            batch_size (int): Number of records per batch

        Returns:
            dict: Results summary with success/failure counts
        """
        results = {
            'total': len(data_list),
            'success': 0,
            'failed': 0,
            'errors': []
        }

        for i in range(0, len(data_list), batch_size):
            batch = data_list[i:i + batch_size]
            try:
                if method == 'create':
                    result = self._execute_xmlrpc(model, method, [batch])
                else:
                    result = self._execute_xmlrpc(model, method, [batch])

                if result is False:
                    # Fallback to JSON-RPC
                    if method == 'create':
                        result = self._execute_jsonrpc(model, method, args=[batch])
                    else:
                        result = self._execute_jsonrpc(model, method, args=[batch])

                if result is not False:
                    results['success'] += len(batch)
                else:
                    results['failed'] += len(batch)
                    results['errors'].append(f"Batch {i // batch_size + 1} failed")

            except Exception as e:
                results['failed'] += len(batch)
                results['errors'].append(f"Batch {i // batch_size + 1} error: {str(e)}")
                logger.error("Batch operation failed: %s", str(e))

        return results