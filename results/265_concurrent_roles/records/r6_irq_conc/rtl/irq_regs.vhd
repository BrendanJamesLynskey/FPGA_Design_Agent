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
    irq_out   : out std_logic);
end entity irq_regs;

architecture rtl of irq_regs is
  constant ID_C : std_logic_vector(31 downto 0) := x"A5000001";
  signal en     : std_logic := '0';
  signal status : std_logic_vector(3 downto 0) := (others => '0');
  signal mask   : std_logic_vector(3 downto 0) := (others => '0');
  signal ctrl_w   : std_logic_vector(31 downto 0);
  signal status_w : std_logic_vector(31 downto 0);
  signal mask_w   : std_logic_vector(31 downto 0);
  signal sel      : std_logic_vector(31 downto 0);
begin

  process (clk)
  begin
    if rising_edge(clk) then
      if rst = '1' then
        en     <= '0';
        status <= (others => '0');
        mask   <= (others => '0');
      else
        -- a new event wins over a simultaneous clear
        if bus_we = '1' and bus_addr = "001" then
          status <= irq_in or (status and not bus_wdata(3 downto 0));
        else
          status <= irq_in or status;
        end if;
        if bus_we = '1' and bus_addr = "000" then
          en <= bus_wdata(0);
        end if;
        if bus_we = '1' and bus_addr = "010" then
          mask <= bus_wdata(3 downto 0);
        end if;
      end if;
    end if;
  end process;

  irq_out <= en when (status and mask) /= "0000" else '0';

  ctrl_w   <= x"0000000" & "000" & en;
  status_w <= x"0000000" & status;
  mask_w   <= x"0000000" & mask;

  sel <= ctrl_w   when bus_addr = "000" else
         status_w when bus_addr = "001" else
         mask_w   when bus_addr = "010" else
         ID_C     when bus_addr = "011" else
         (others => '0');

  bus_rdata <= sel when bus_re = '1' else (others => '0');

end architecture rtl;
