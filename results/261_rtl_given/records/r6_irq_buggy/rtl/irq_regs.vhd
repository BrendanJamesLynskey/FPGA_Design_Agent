-- Interrupt register block: control, W1C status, mask, read-only id. See spec.md for the behaviour.
library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;

entity irq_regs is
  port (
    clk       : in  std_logic;
    rst       : in  std_logic;
    bus_we    : in  std_logic;
    bus_re    : in  std_logic;
    bus_addr  : in  std_logic_vector(2 downto 0);
    bus_wdata : in  std_logic_vector(31 downto 0);
    bus_rdata : out std_logic_vector(31 downto 0);
    irq_in    : in  std_logic_vector(3 downto 0);
    irq_out   : out std_logic
  );
end entity irq_regs;

architecture rtl of irq_regs is
  constant ID_VALUE : std_logic_vector(31 downto 0) := x"A5000001";
  signal enable     : std_logic;
  signal status     : std_logic_vector(3 downto 0);
  signal mask       : std_logic_vector(3 downto 0);
begin
  process (clk)
    variable idx : integer range 0 to 7;
  begin
    if rising_edge(clk) then
      if rst = '1' then
        enable <= '0';
        status <= (others => '0');
        mask   <= (others => '1');
      else
        idx := to_integer(unsigned(bus_addr(1 downto 0)));
        -- new events set their flag; a flag set and cleared in the same clock stays set
        if not (bus_re = '1' and idx = 1) then
          status <= status or irq_in;
        end if;
        if bus_we = '1' then
          case idx is
            when 0 => enable <= bus_wdata(0);
            when 1 => status <= (status and bus_wdata(3 downto 0)) or irq_in;
            when 2 => mask <= bus_wdata(3 downto 0);
            when others => null;
          end case;
        end if;
      end if;
    end if;
  end process;

  process (bus_re, bus_addr, enable, status, mask)
    variable r : std_logic_vector(31 downto 0);
  begin
    r := (others => '0');
    if bus_re = '1' then
      case to_integer(unsigned(bus_addr(1 downto 0))) is
        when 0 => r(0) := enable;
        when 1 => r(3 downto 0) := status;
        when 2 => r(3 downto 0) := mask;
        when 3 => r := ID_VALUE;
        when others => null;
      end case;
    end if;
    bus_rdata <= r;
  end process;

  irq_out <= enable when (status and mask) /= "0000" else '0';
end architecture rtl;
