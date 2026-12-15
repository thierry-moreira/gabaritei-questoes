describe('barras declaradas com data-bar-width', () => {
    beforeEach(() => {
        jest.resetModules();
        document.body.innerHTML = `<span id="normal" data-bar-width="42.5"></span>
          <span id="alto" data-bar-width="140"></span><span id="baixo" data-bar-width="-5"></span>
          <span id="invalido" data-bar-width="abc"></span>`;
        require('../progresso.js');
        document.dispatchEvent(new Event('DOMContentLoaded'));
    });

    test('aplica percentual e limita ao intervalo de 0 a 100', () => {
        expect(document.getElementById('normal').style.width).toBe('42.5%');
        expect(document.getElementById('normal').style.getPropertyValue('--bar-width')).toBe('42.5%');
        expect(document.getElementById('alto').style.width).toBe('100%');
        expect(document.getElementById('baixo').style.width).toBe('0%');
        expect(document.getElementById('invalido').style.width).toBe('0%');
    });
});
