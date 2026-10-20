"""Bounded read-only observations of the original manager's properties handler.

The requestor audit token and target process PID are independent identities.
Observed code-signing status bytes never supply a replacement kernel answer.
"""
import json
import struct

from tools.bootstrap_port_capture import BootstrapPortCapture, signed32


def signed64(value):
    return struct.unpack('<q', struct.pack('<Q', value))[0]


class ManagerPropertiesCapture:
    def __init__(self, metadata, memory, maps):
        self.metadata, self.memory = metadata, memory
        self.reader = BootstrapPortCapture({}, memory, maps)
        self.scopes, self.counts = {}, {}
        self.sequence = 0
        self.budget = dict(emitted=0, emitted_bytes=0, record_drops=0, byte_drops=0)

    def count(self, key):
        self.counts[key] = self.counts.get(key, 0) + 1

    def pointed(self, address, size):
        try:
            raw = self.memory(address, size)
            if len(raw) != size:
                raise ValueError('short read')
            return dict(address=address, size=size, bytes=raw.hex(),
                        value=int.from_bytes(raw, 'little'))
        except Exception as error:
            return dict(address=address, size=size, unavailable=str(error))

    def caller_matches(self, regs, name):
        try:
            caller = self.reader.caller(regs)
            parts = caller['mapping'].split(maxsplit=5)
            expected = self.metadata[name]
            offset = int(parts[2], 16) + caller['return_pc'] - int(parts[0].split('-')[0], 16)
            if (parts[5].endswith(expected['image_suffix']) and offset == expected['file_offset']
                    and caller['bytes_before_return'] == expected['bytes_before_return']):
                return caller
        except Exception:
            pass
        return None

    def capture(self, action, regs, thread):
        value = self._capture(action, regs, thread)
        if value is None:
            return None
        size = len(json.dumps(value).encode())
        if self.budget['emitted'] >= self.metadata.get('maximum_records', 512):
            self.budget['record_drops'] += 1
            return None
        if self.budget['emitted_bytes'] + size > self.metadata.get('maximum_record_bytes', 2*1024*1024):
            self.budget['byte_drops'] += 1
            return None
        self.budget['emitted'] += 1
        self.budget['emitted_bytes'] += size
        return value

    def _capture(self, action, regs, thread):
        scopes = self.scopes.setdefault(thread, {})
        if action == 'handler-entry':
            frame = regs['rsp'] - 8
            if frame in scopes:
                del scopes[frame]
                self.count('handler-frame-reused')
            if (self.sequence >= self.metadata.get('maximum_scopes', 16) or
                    len(scopes) >= self.metadata.get('maximum_nested_scopes', 4)):
                self.count('handler-limit')
                return None
            caller = self.caller_matches(regs, 'handler_caller')
            if not caller:
                self.count('handler-caller-unmatched')
                return None
            token = self.pointed(regs['rsi'], 32)
            if 'bytes' not in token:
                self.count('handler-audit-unavailable')
                return dict(boundary='unselected handler audit unavailable', requestor_audit=token)
            audit = list(struct.unpack('<8I', bytes.fromhex(token['bytes'])))
            if audit[5] != self.metadata['requestor_namespace_pid']:
                self.count('handler-other-requestor')
                return None
            self.sequence += 1
            scope = dict(id=self.sequence, frame=frame, job=regs['rdi'], request=regs['rdx'],
                         reply_slot=regs['rcx'], audit_pointer=regs['rsi'], requestor_audit=audit,
                         caller=caller, target_matches=False)
            scopes[frame] = scope
            self.count('begun')
            return dict(scope_id=scope['id'], boundary='actual routine712 handler entry',
                        handler_frame=frame, job=scope['job'], request=scope['request'],
                        reply_slot=scope['reply_slot'], requestor_audit_pointer=scope['audit_pointer'],
                        requestor_audit=audit, caller=caller, target_pid_not_yet_read=True)
        if action in ('helper-entry', 'backend-entry'):
            new_frame = regs['rsp'] - 8
            for old in scopes.values():
                helper = old.get('helper', {})
                if action == 'helper-entry' and helper.get('frame') == new_frame:
                    old.pop('helper', None)
                    self.count('helper-frame-reused')
                elif action == 'backend-entry' and helper.get('csops', {}).get('backend_frame') == new_frame:
                    helper['csops'].pop('backend_frame', None)
                    self.count('backend-frame-reused')
        parent_actions = ('handler-pid-call', 'handler-pid-result', 'helper-call',
                          'helper-result', 'handler-success', 'denial-branch',
                          'error-serialize-call', 'handler-close')
        if action in parent_actions:
            scope = scopes.get(regs['rbp'])
        elif action == 'helper-entry':
            scope = scopes.get(regs['rbp'])
            if not scope or not scope.get('helper_pending'):
                scope = None
        else:
            matches = [s for s in scopes.values() if s.get('helper') and
                       s['helper'].get('frame') == regs['rbp']]
            if action == 'backend-entry':
                matches = [s for s in scopes.values() if s.get('helper', {}).get('csops') and
                           all(s['helper']['csops'][key] == regs[register] for key, register in (
                               ('pid', 'rdi'), ('operation', 'rsi'), ('output', 'rdx'),
                               ('length', 'rcx'), ('audit_pointer', 'r8')))]
            elif action == 'backend-result':
                matches = [s for s in scopes.values() if s.get('helper', {}).get('csops', {}).get(
                           'backend_frame') == regs['rbp']]
            scope = matches[-1] if matches else None
        if not scope:
            self.count('unselected-'+action)
            return None
        result = dict(scope_id=scope['id'], handler_frame=scope['frame'],
                      request=scope['request'], requestor_audit=scope['requestor_audit'],
                      target_pid=scope.get('target_pid'), target_matches=scope['target_matches'])
        if action == 'handler-pid-call':
            key = self.reader.bounded_text(regs['rsi'])
            selected = regs['rdi'] == scope['request'] and key['terminated'] and key['text'] == 'pid'
            scope['pid_call_selected'] = selected
            result.update(actual_request=regs['rdi'], key=key, pid_call_selected=selected)
        elif action == 'handler-pid-result':
            scope['target_pid'] = signed32(regs['rax'])
            scope['target_matches'] = bool(scope.get('pid_call_selected') and
                scope['target_pid'] == self.metadata['target_namespace_pid'])
            result.update(raw_pid_result=regs['rax'], target_pid=scope['target_pid'],
                          target_matches=scope['target_matches'])
        elif action == 'handler-close':
            result.update(raw_handler_result=regs['rax'], helper_observed=scope.get('helper_observed', False),
                          helper_pending_at_close=bool(scope.get('helper_pending')),
                          helper_active_at_close=bool(scope.get('helper')),
                          target_pid_not_read='target_pid' not in scope)
            # Only the selected target's original recorded out-pointer permits
            # this eight-byte read. Bypass/early cases still close their scope.
            if scope['target_matches']:
                result['reply_output'] = self.pointed(scope['reply_slot'], 8)
            del scopes[scope['frame']]
            self.count('closed')
        elif not scope['target_matches']:
            self.count('other-target-'+action)
            return None
        elif action == 'helper-call':
            matched = regs['rdi'] == scope['audit_pointer'] and regs['rsi'] & 0xffffffff == 0x04000000
            scope.pop('helper', None)
            scope.pop('helper_al', None)
            scope['helper_pending'] = matched
            result.update(actual_audit_pointer=regs['rdi'], actual_mask=regs['rsi'] & 0xffffffff,
                          helper_call_selected=matched)
        elif action == 'helper-entry':
            caller = self.caller_matches(regs, 'helper_caller')
            if not caller or regs['rdi'] != scope['audit_pointer'] or regs['rsi'] & 0xffffffff != 0x04000000:
                self.count('helper-entry-unmatched')
                scope['helper_pending'] = False
                return None
            scope['helper'] = dict(frame=regs['rsp'] - 8, mask=regs['rsi'] & 0xffffffff)
            scope['helper_observed'] = True
            scope['helper_pending'] = False
            result.update(helper_frame=scope['helper']['frame'], actual_mask=scope['helper']['mask'], caller=caller)
        elif action == 'helper-result':
            result.update(raw_helper_result=regs['rax'], helper_al=regs['rax'] & 0xff,
                          matched_helper_interval=bool(scope.get('helper')))
            scope['helper_al'] = regs['rax'] & 0xff if scope.get('helper') else None
            scope.pop('helper', None)
            scope['helper_pending'] = False
        elif action == 'handler-success':
            result.update(boundary='actual handler platform-status success continuation',
                          matched_positive_helper=bool(scope.get('helper_al')),
                          helper_al=scope.get('helper_al'))
        elif action == 'denial-branch':
            result['boundary'] = 'actual taken handler denial branch'
        elif action == 'error-serialize-call':
            result.update(reply_object=regs['rdi'], key=self.reader.bounded_text(regs['rsi']),
                          error_value_signed64=signed64(regs['rdx']))
        elif action == 'csops-call':
            helper = scope['helper']
            selected = (regs['rdi'] & 0xffffffff == scope['requestor_audit'][5] and
                        regs['rsi'] & 0xffffffff == 0 and regs['rdx'] == helper['frame'] - 12 and
                        regs['rcx'] == 4 and regs['r8'] == scope['audit_pointer'])
            helper.pop('csops', None)
            result.update(pid=regs['rdi'] & 0xffffffff, operation=regs['rsi'] & 0xffffffff,
                          output_pointer=regs['rdx'], output_length=regs['rcx'], audit_pointer=regs['r8'],
                          csops_call_selected=selected)
            if selected:
                actual_audit = self.pointed(regs['r8'], 32)
                token = list(struct.unpack('<8I', bytes.fromhex(actual_audit['bytes']))) if 'bytes' in actual_audit else None
                selected = token == scope['requestor_audit']
                result.update(actual_audit=actual_audit, audit_matches_handler=selected,
                              csops_call_selected=selected)
            if selected:
                helper['csops'] = dict(pid=regs['rdi'], operation=regs['rsi'], output=regs['rdx'],
                                      length=regs['rcx'], audit_pointer=regs['r8'])
                result['before_call_output'] = self.pointed(regs['rdx'], 4)
        elif action in ('backend-entry', 'backend-result', 'public-raw-result', 'csops-result',
                        'csops-errno-pointer', 'csops-success-mask'):
            helper = scope['helper']; call = helper.get('csops')
            if not call:
                self.count('unselected-'+action)
                return None
            result['helper_frame'] = helper['frame']
            if action == 'backend-entry':
                # The current provider jumps to its adapter before creating a
                # frame. Its RBP still belongs to an earlier caller.
                if self.metadata.get('backend_entry_kind') == 'tail-dispatch':
                    result.update(backend_entry_kind='tail-dispatch',
                                  backend_return_stack=regs['rsp'],
                                  backend_return_pc=self.pointed(regs['rsp'], 8))
                else:
                    call['backend_frame'] = regs['rsp'] - 8
                    result['backend_frame'] = call['backend_frame']
                result.update(actual_arguments=dict(call),
                              actual_backend_audit=self.pointed(call['audit_pointer'], 32))
            elif action == 'csops-errno-pointer':
                if call.get('public_status', 0) == 0:
                    self.count('errno-without-public-failure')
                    return None
                result['actual_error_pointer_read'] = self.pointed(regs['rax'], 4)
            else:
                if action == 'csops-success-mask' and call.get('public_status') != 0:
                    self.count('mask-without-public-success')
                    return None
                result.update(raw_result=regs['rax'], signed_result=signed64(regs['rax']),
                              observed_eflags=regs.get('eflags'),
                              output_after_boundary=self.pointed(call['output'], 4))
                if action == 'csops-result':
                    call['public_status'] = signed32(regs['rax'])
                    result['public_status_signed32'] = call['public_status']
                if action == 'csops-success-mask':
                    result['actual_mask'] = regs['rbx'] & 0xffffffff
        else:
            raise ValueError('unknown manager properties action '+action)
        self.count(action)
        return result

    def summary(self):
        return dict(scopes_begun=self.sequence, remaining_scopes={str(t):list(v.values())
                    for t,v in self.scopes.items() if v}, counts=self.counts, budget=self.budget,
                    identity_scope='requestor auditPID and requested targetPID are independent; versions observed only')
