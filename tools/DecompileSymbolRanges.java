import ghidra.app.cmd.disassemble.DisassembleCommand;
import ghidra.app.decompiler.DecompInterface;
import ghidra.app.decompiler.DecompileResults;
import ghidra.app.script.GhidraScript;
import ghidra.program.model.address.Address;
import ghidra.program.model.address.AddressSet;
import ghidra.program.model.listing.Function;
import ghidra.program.model.listing.FunctionIterator;

/** Decompile explicit inclusive address ranges in an ephemeral imported program. */
public class DecompileSymbolRanges extends GhidraScript {
    private void markStackCheckFailure(FunctionIterator functions) throws Exception {
        while (functions.hasNext()) {
            Function function = functions.next();
            if (function.getName().replaceFirst("^_+", "").equals("stack_chk_fail")) {
                function.setNoReturn(true);
            }
        }
    }

    @Override
    public void run() throws Exception {
        // Imported Mach-O stubs need this metadata when auto-analysis is disabled.
        markStackCheckFailure(currentProgram.getFunctionManager().getExternalFunctions());
        markStackCheckFailure(currentProgram.getFunctionManager().getFunctions(true));
        DecompInterface decompiler = new DecompInterface();
        try {
            decompiler.openProgram(currentProgram);
            for (String range : getScriptArgs()) {
                String[] endpoints = range.split(":", -1);
                if (endpoints.length != 2) {
                    throw new IllegalArgumentException("Expected START:END: " + range);
                }
                Address start = toAddr(endpoints[0]);
                Address end = toAddr(endpoints[1]);
                if (start.compareTo(end) > 0 || !currentProgram.getMemory().contains(start)
                        || !currentProgram.getMemory().contains(end)) {
                    throw new IllegalArgumentException("Invalid mapped range: " + range);
                }
                AddressSet body = new AddressSet(start, end);
                DisassembleCommand command = new DisassembleCommand(start, body, true);
                if (!command.applyTo(currentProgram, monitor)) {
                    throw new IllegalStateException("Disassembly failed: " + range);
                }
                Function function = getFunctionAt(start);
                if (function == null) {
                    function = createFunction(start, null);
                }
                if (function == null) {
                    throw new IllegalStateException("No function at " + start);
                }
                function.setBody(body);
                DecompileResults result = decompiler.decompileFunction(function, 60, monitor);
                if (!result.decompileCompleted() || result.getDecompiledFunction() == null) {
                    throw new IllegalStateException("Decompile failed: " + result.getErrorMessage());
                }
                println("RANGE " + range + " FUNCTION " + function.getName());
                println(result.getDecompiledFunction().getC());
            }
        } finally {
            decompiler.dispose();
        }
    }
}
