// Checks the actual page script without external dependencies or a live server.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const template = fs.readFileSync(path.join(__dirname, 'templates/index2.html'), 'utf8');
const script = template.match(/<script>([\s\S]*?)<\/script>/)[1]
    .replace(/^\s*cargarAnticipos\(\);\s*$/m, '')
    .replace(/^\s*cargarUsuarios\(\);\s*$/m, '');
const elements = new Map();
function element(id) {
    if (!elements.has(id)) elements.set(id, {
        _value: '',
        get value() { return this._value; },
        set value(value) { this._value = String(value); },
        innerHTML: '', textContent: '', disabled: false,
        dataset: {}, style: {}, files: [], readOnly: false,
        setAttribute() {}, checkValidity() { return true; },
        classList: { add() {}, remove() {} },
    });
    return elements.get(id);
}
const context = vm.createContext({
    console, Intl, Date, FormData, setTimeout, clearTimeout,
    document: {
        getElementById: element,
        querySelector: () => ({ content: 'test-csrf' }),
        querySelectorAll: () => [], addEventListener() {},
    },
    window: {},
});
vm.runInContext(script, context);
const run = code => vm.runInContext(code, context);

async function main() {
    run(`ANTICIPOS = [{id: 1, codigo: '000123-A', responsable: 'Manual',
        valor: 1250.75, archivos: [{nombre: 'soporte.pdf', url: '/media/soporte.pdf', tipo: 'PDF', icono: 'PDF'}]}];`);
    run('renderArchivos()');
    assert.match(element('archivosGrid').innerHTML, /soporte\.pdf/);
    assert.match(element('archivosGrid').innerHTML, /000123-A/);

    run(`ANTICIPOS[0].legalizacion = {codigo: '00045-L', estado: 'aprobada',
        fechaPresentado: '2026-11-12', fechaResultado: '2026-11-13',
        presentado: 1250.75, reconocido: 1250.75};`);
    element('lgAnticipo').value = '000123-A';
    run('cargarLegalizacionManual()');
    assert.equal(element('lgCodigo').value, '00045-L');
    assert.equal(element('lgCodigo').readOnly, true);
    assert.equal(element('lgPresentado').value, '1250.75');
    assert.equal(element('lgFechaResultado').value, '2026-11-13');

    run('fillLegalizarSelect()');
    assert.match(element('anticiposDisponibles').innerHTML, /000123-A/);
    assert.equal(element('lgCodigo').value, '');
    assert.equal(element('lgCodigo').readOnly, false);

    run(`postForm = (url, fd) => { globalThis.sent = Object.fromEntries(fd.entries()); return Promise.resolve({ok: true}); };
        cargarAnticipos = () => Promise.resolve();`);
    element('naCodigo').value = '000777-A';
    element('naValor').value = '1234.56';
    element('naResponsable').value = '1';
    element('naFecha').value = '2026-11-12';
    element('naProyecto').value = 'Proyecto Norte';
    run('guardarAnticipo()');
    assert.equal(context.sent.codigo, '000777-A');
    assert.equal(context.sent.valor, '1234.56');
    assert.equal(context.sent.proyecto, 'Proyecto Norte');
    await new Promise(resolve => setImmediate(resolve));
    assert.equal(element('naGuardar').disabled, false);

    context.sent = null;
    element('naCodigo').value = '000888-A';
    element('naValor').value = '-100';
    run('guardarAnticipo()');
    assert.equal(context.sent, null, 'Negative values must not be submitted as positive amounts');

    element('lgAnticipo').value = '000123-A';
    run('cargarLegalizacionManual()');
    run('guardarLegalizacion()');
    assert.equal(context.sent.codigo, '00045-L');
    assert.equal(context.sent.valor_presentado, '1250.75');
    assert.equal(context.sent.valor_reconocido, '1250.75');
    assert.equal(context.sent.fecha_resultado, '2026-11-13');
    assert.equal('origen' in context.sent, false);
    assert.equal('mensaje_id_correo' in context.sent, false);
    await new Promise(resolve => setImmediate(resolve));
    console.log('Frontend manual: archivos, edición, códigos, fechas y decimales verificados.');
}
main().catch(error => { console.error(error); process.exitCode = 1; });
